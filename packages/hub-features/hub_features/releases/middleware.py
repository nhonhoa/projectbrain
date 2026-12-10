"""Release gate + dev mode switched by URL (``?mode=dev`` / ``?mode=normal``)."""

from __future__ import annotations

import logging
from urllib.parse import urlencode

from django.http import HttpResponse, HttpResponseRedirect
from django.template import engines
from django.utils.html import escape

from . import conf, services
from .registry import PUBLIC, load_registry

logger = logging.getLogger(__name__)


def feature_cache(request) -> dict:
    """Per-request cache of release state (menus calling many tags cause no N+1)."""
    cache = getattr(request, "_feature_cache", None)
    if cache is None:
        cache = request._feature_cache = {}
    return cache


def is_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


def default_htmx_error(request, message) -> HttpResponse:
    return HttpResponse(f'<div class="hub-feat-error">{escape(message)}</div>')


def render_in_base(request, body_template, context, status=200) -> HttpResponse:
    """Render ``body_template`` inside ``BASE_TEMPLATE``'s ``CONTENT_BLOCK`` (block name is configurable)."""
    source = (
        "{% extends hub_features_base %}"
        "{% block " + conf.get("CONTENT_BLOCK") + " %}{% include hub_features_body %}{% endblock %}"
    )
    template = engines["django"].from_string(source)
    ctx = {**context, "hub_features_base": conf.get("BASE_TEMPLATE"), "hub_features_body": body_template}
    return HttpResponse(template.render(ctx, request), status=status)


class FeatureGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        authed = bool(user is not None and user.is_authenticated)
        session = getattr(request, "session", None)
        session_key = conf.get("SESSION_KEY")
        param = conf.get("QUERY_PARAM")
        request.dev_mode = bool(authed and session is not None and session.get(session_key))
        mode = request.GET.get(param) if request.method == "GET" else None
        if authed and session is not None and mode in ("dev", "normal"):
            session[session_key] = mode == "dev"
            query = urlencode(_params_without(request, param))
            return HttpResponseRedirect(request.path + ("?" + query if query else ""))
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        match = getattr(request, "resolver_match", None)
        if user is None or not user.is_authenticated or match is None:
            return None  # not signed in: the view handles its own login
        url_name = match.view_name
        key = services.feature_for_url(url_name)
        if key is None:
            return None
        scope = services.current_scope(request)
        cache = feature_cache(request)
        dev_mode = getattr(request, "dev_mode", False)
        if not services.is_visible(user, scope, key, dev_mode, cache):
            return self._gated(request, key)
        if conf.get("USAGE_LOG") and services.feature_status(key, cache) != PUBLIC:
            try:
                services.record_usage(user, scope, key, url_name)
            except Exception:  # usage stats must never block a request
                logger.exception("record_usage failed (feature=%s)", key)
        return None

    @staticmethod
    def _dev_url(request):
        param = conf.get("QUERY_PARAM")
        params = _params_without(request, param) + [(param, "dev")]
        return request.path + "?" + urlencode(params)

    def _gated(self, request, key):
        feature = load_registry().features[key]
        if is_htmx(request):
            message = (
                f"Tính năng \"{feature.label}\" đang thử nghiệm, chưa phát hành. "
                f"Muốn dùng thử, mở trang này ở chế độ dev (thêm ?{conf.get('QUERY_PARAM')}=dev vào địa chỉ)."
            )
            handler = conf.load_callable(conf.get("HTMX_ERROR") or default_htmx_error)
            return handler(request, message)
        return render_in_base(
            request, "hub_features/releases/gated.html",
            {"feature": feature, "dev_url": self._dev_url(request)}, status=404,
        )


def _params_without(request, param):
    return [(k, v) for k, vs in request.GET.lists() for v in vs if k != param]
