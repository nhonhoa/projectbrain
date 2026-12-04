"""Framework-free helpers for pages served inside an iframe: error page HTML, frame headers, static files."""

import html
import json
import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

_ORIGIN_RE = re.compile(r"^(?:'self'|'none'|https?://[A-Za-z0-9.\-]+(?::\d+)?|https?://\*\.[A-Za-z0-9.\-]+)$")

# status -> (title, text); anything else is "session expired" (404, 401, 410...).
_MESSAGES = {
    403: ("Không có quyền truy cập", "Bạn không có quyền thực hiện thao tác này."),
    500: ("Đã xảy ra lỗi", "Hệ thống gặp lỗi khi xử lý yêu cầu. Vui lòng thử lại."),
    503: ("Dịch vụ tạm thời gián đoạn", "Dịch vụ đăng nhập tạm thời không phản hồi. Vui lòng thử lại sau."),
}
_EXPIRED = ("Phiên làm việc đã hết hạn", 'Phiên đã hết hạn hoặc không còn tồn tại. Bấm "Làm mới" để mở lại.')

_STYLE = (
    "body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:0;background:#f8fafc;color:#0f172a}"
    ".box{max-width:420px;margin:48px auto;padding:24px;text-align:center}"
    "button{margin-top:16px;padding:8px 20px;border:0;border-radius:6px;background:#2563eb;color:#fff;"
    "font-size:14px;cursor:pointer}"
    "small{display:block;margin-top:12px;color:#64748b}"
)


def static_dir() -> Path:
    """Folder holding ``embed-frame.js`` and ``embed-host.js`` (mount it as static files).

    :return: absolute path of ``hub_embed/static/hub_embed``.
    """
    return Path(__file__).resolve().parent.parent / "static" / "hub_embed"


@lru_cache(maxsize=1)
def _frame_js() -> str:
    """Source of ``embed-frame.js``, safe to inline in a ``<script>`` element."""
    return (static_dir() / "embed-frame.js").read_text(encoding="utf-8").replace("</", "<\\/")


def frame_headers(allowed_origins: str | Iterable[str]) -> dict:
    """Response headers for a page that may be framed by ``allowed_origins``.

    ``Referrer-Policy`` is ``same-origin``, never ``no-referrer``: with ``no-referrer`` the browser sends
    ``Origin: null`` on same-site form POSTs and CSRF origin checks reject them.

    :param allowed_origins: origins allowed to embed the page (``https://host.example``), one string
        (space-separated) or an iterable. Empty -> ``'none'``.
    :return: ``{"Content-Security-Policy": "frame-ancestors ...", "Referrer-Policy": "same-origin"}``.
    :raises ValueError: an entry is not an origin (header injection guard).
    """
    items = allowed_origins.split() if isinstance(allowed_origins, str) else list(allowed_origins or ())
    origins = []
    for item in items:
        origin = str(item).strip().rstrip("/")
        if not _ORIGIN_RE.match(origin):
            raise ValueError(f"not an origin: {item!r}")
        if origin not in origins:
            origins.append(origin)
    return {
        "Content-Security-Policy": "frame-ancestors " + (" ".join(origins) if origins else "'none'"),
        "Referrer-Policy": "same-origin",
    }


def render_error_page(status: int, detail: str = "", *, error_code: str = "", refresh: bool = True) -> str:
    """HTML of the embeddable error page (Vietnamese, like the Django template).

    The page inlines ``embed-frame.js`` (no static mount needed): it reports its height, a "Làm mới"
    button (``data-hub-embed-refresh``) posts ``hub-embed:refresh`` to the host (reloads when not framed), and
    it emits ``hub-embed:event`` ``error`` with ``{status, error_code}``.

    :param status: HTTP status; 403, 500 and 503 have their own text, anything else reads "session expired".
    :param detail: short technical hint (escaped; must not contain a token).
    :param error_code: machine-readable code, shown in ``data-error-code`` and sent with the event.
    :param refresh: show the refresh button.
    :return: the HTML document.
    """
    title, text = _MESSAGES.get(int(status), _EXPIRED)
    if not refresh and title == _EXPIRED[0]:
        text = "Phiên đã hết hạn hoặc không còn tồn tại."
    button = '<button type="button" id="hub-embed-refresh" data-hub-embed-refresh>Làm mới</button>'
    if not refresh:
        button = ""
    event = json.dumps({"status": int(status), "error_code": error_code or ""}).replace("</", "<\\/")
    return (
        '<!DOCTYPE html>\n<html lang="vi">\n<head>\n<meta charset="utf-8">\n'
        "<title>Không mở được nội dung</title>\n"
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<style>{_STYLE}</style>\n</head>\n<body>\n"
        f'<div class="box" data-status="{int(status)}" data-error-code="{html.escape(error_code or "")}">\n'
        f"<h2>{html.escape(title)}</h2>\n<p>{html.escape(text)}</p>\n{button}\n"
        f"<small>{html.escape(detail or '')}</small>\n</div>\n"
        f"<script>\n{_frame_js()}\n</script>\n"
        "<script>\n"
        "HubEmbedFrame.init();\n"
        f"HubEmbedFrame.emit('error', {event});\n"
        "var b = document.getElementById('hub-embed-refresh');\n"
        "if (b) { b.addEventListener('click', function () {"
        " if (window.parent === window) { window.location.reload(); } }); }\n"
        "</script>\n</body>\n</html>\n"
    )
