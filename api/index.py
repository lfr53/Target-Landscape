"""Vercel serverless entrypoint.

The application itself lives in ``web/app.py`` exactly as it does for a normal
server (`uvicorn web.app:app`). This file exists because Vercel requires the
entrypoint to sit under `api/`, and because of one routing detail that has to
be undone before FastAPI sees the request.

**Why the path has to be put back.** Only `/api/*` reaches a function under
`api/` by default, so `vercel.json` rewrites every path to this one. But a
Vercel rewrite *replaces* the path it matched: the platform's own example is
`/resize/800/600` with a destination of `/api/sharp`, which arrives as
`/api/sharp?width=800&height=600`. Applied here, every request — `/`,
`/target/KRAS`, `/api/health` alike — arrived as `/api/index`, which is not a
route this app declares, so FastAPI correctly answered 404 to all of them.

So the rewrite carries the original path in a query parameter and this
wrapper restores it before delegating. The parameter is removed again, so a
handler never sees it. If it is absent the request passes through untouched,
which keeps the file correct under the other reading of rewrite semantics
(that the original path survives) and when the function is hit directly.

Everything else that differs on Vercel — cache directories under /tmp because
the rest of the filesystem is read-only, and a build that runs inside one
request instead of as a background job — is handled in `web/app.py` and
`landscape/config.py`, keyed off the `VERCEL` environment variable.
"""

from __future__ import annotations

import os
import sys
from typing import Any
from urllib.parse import parse_qsl, urlencode

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from web.app import app as _application  # noqa: E402  (after the sys.path fix, by design)

# Chosen to be something no caller would send by accident; it is stripped
# before the request reaches a route, so it never appears in a handler.
_PATH_PARAM = "__vpath"


def _restore(scope: dict[str, Any]) -> dict[str, Any]:
    """Put the caller's own path back, and take the marker out of the query."""
    raw = scope.get("query_string") or b""
    if _PATH_PARAM.encode() not in raw:
        return scope

    pairs = parse_qsl(raw.decode("latin-1"), keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if k != _PATH_PARAM]
    original = next((v for k, v in pairs if k == _PATH_PARAM), "")

    path = "/" + original.lstrip("/")
    query = urlencode(kept).encode("latin-1")
    return {**scope, "path": path, "raw_path": path.encode("utf-8"), "query_string": query}


async def app(scope, receive, send):
    if scope.get("type") == "http":
        scope = _restore(scope)
    await _application(scope, receive, send)


__all__ = ["app"]
