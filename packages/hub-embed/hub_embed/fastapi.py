"""FastAPI / Starlette adapter (``pip install "hub-embed[fastapi]"``).

Responses for a provider app built on FastAPI: an embeddable error page, the launch API error body, frame
headers and the static folder of the JS helpers. Token and SSO logic live in :mod:`hub_embed.core`.
"""

from pathlib import Path

from fastapi.responses import HTMLResponse, JSONResponse

from hub_embed.core import (
    LaunchTokenInvalid,
    MemoryLaunchStore,
    frame_headers,
    render_error_page,
)
from hub_embed.core import static_dir as _static_dir
from hub_embed.errors import EmbedLaunchError

__all__ = [
    "MemoryLaunchStore",
    "embed_error_response",
    "frame_headers",
    "launch_error_json",
    "static_dir",
]

_NO_STORE = {"Cache-Control": "no-store"}


def static_dir() -> Path:
    """Folder of ``embed-frame.js`` / ``embed-host.js``, e.g.
    ``app.mount("/static/hub_embed", StaticFiles(directory=static_dir()), name="hub_embed")``.

    :return: absolute path.
    """
    return _static_dir()


def embed_error_response(exc_or_message, status_code: int | None = None, *, error_code: str = "",
                         refresh: bool = True, allowed_origins=None) -> HTMLResponse:
    """Embeddable error page (no ``X-Frame-Options``) with a "Làm mới" button and ``embed-frame.js`` inlined.

    :param exc_or_message: an exception (``EmbedLaunchError`` gives its status and code;
        ``LaunchTokenInvalid`` is 404 "session expired") or a message string. The text is shown as a small
        hint: never put a token in it.
    :param status_code: HTTP status; default from the exception, else 404.
    :param error_code: machine-readable code; default from the exception.
    :param refresh: show the refresh button (posts ``hub-embed:refresh`` to the host).
    :param allowed_origins: when given, adds :func:`frame_headers` for these origins.
    :return: ``HTMLResponse`` with ``Cache-Control: no-store`` and ``Referrer-Policy: same-origin``.
    """
    if status_code is None:
        status_code = int(getattr(exc_or_message, "status_code", 0) or 404)
    if not error_code:
        error_code = str(getattr(exc_or_message, "error_code", "") or "")
    detail = str(exc_or_message or "")
    if isinstance(exc_or_message, LaunchTokenInvalid) and not detail:
        detail = "Session expired or not found."
    headers = {**_NO_STORE, "Referrer-Policy": "same-origin"}
    if allowed_origins is not None:
        headers.update(frame_headers(allowed_origins))
    body = render_error_page(status_code, detail, error_code=error_code, refresh=refresh)
    return HTMLResponse(body, status_code=status_code, headers=headers)


def launch_error_json(exc: EmbedLaunchError) -> JSONResponse:
    """Launch API error response: status ``exc.status_code``, body ``exc.as_response_data()``.

    :param exc: the launch error.
    :return: ``JSONResponse`` with ``Cache-Control: no-store``.
    """
    return JSONResponse(exc.as_response_data(), status_code=int(exc.status_code), headers=dict(_NO_STORE))
