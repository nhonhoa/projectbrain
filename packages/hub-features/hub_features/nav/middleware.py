"""Optional permission middleware: 403 when a URL needs permission codes the user does not hold."""

from __future__ import annotations

import logging

from django.http import HttpResponseForbidden

from . import conf, services

logger = logging.getLogger("hub_features.nav")


class NavPermissionMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        match = getattr(request, "resolver_match", None)
        if user is None or not user.is_authenticated or match is None:
            return None  # not signed in: the view handles its own login
        url_name = match.view_name
        if url_name in conf.public_url_names():
            return None
        codes = {code for code, names in conf.permissions().items() if url_name in names}
        if not codes or codes & services.allowed_codes(request):
            return None  # unmapped routes pass; deny-by-default lives in the ALLOWED_CODES hook
        logger.warning("nav permission denied: user=%s url_name=%s required_codes=%s",
                       user, url_name, ",".join(sorted(codes)))
        view = conf.get("FORBIDDEN_VIEW")
        if view:
            return conf.resolve(view)(request, url_name, tuple(sorted(codes)))
        return HttpResponseForbidden(conf.get("FORBIDDEN_MESSAGE") or conf.text("forbidden"))
