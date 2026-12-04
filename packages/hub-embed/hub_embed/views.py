"""View helpers for pages rendered inside an iframe."""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.clickjacking import xframe_options_exempt

from hub_embed.tokens import LaunchTokenInvalid, issue_launch_token, read_launch_token

logger = logging.getLogger(__name__)

ERROR_TEMPLATE = "hub_embed/embed_error.html"


class EmbedViewMixin:
    """Mixin for class-based views served inside an iframe, opened with a launch token.

    The URL must contain a ``token`` kwarg. After dispatch, ``self.launch_payload`` holds the payload and
    ``self.embed_user`` the active user (or ``None``). The user is re-fetched on every request.
    Subclasses MUST re-check business permission in every POST handler: the token only proves that a launch
    happened, not that the action is allowed.

    Attributes:
        allowed_modes: launch token modes this view accepts.
        error_template: template for error pages (embeddable, so the iframe shows it).
    """

    allowed_modes: tuple = ()
    error_template = ERROR_TEMPLATE
    launch_payload: dict
    embed_user = None

    @method_decorator(xframe_options_exempt)
    def dispatch(self, request, *args, **kwargs):
        """Validate the token, then run the view; map failures to embeddable error pages.

        :return: the view response, or a 404/403/500 error page (all without ``X-Frame-Options``).
        """
        try:
            self.launch_payload = self._read_payload(kwargs.get("token", ""))
            self.embed_user = self._load_user(self.launch_payload)
            return super().dispatch(request, *args, **kwargs)
        except (LaunchTokenInvalid, Http404) as exc:
            return self.render_embed_error(request, 404, _message(exc, "Session expired or not found."))
        except PermissionDenied as exc:
            return self.render_embed_error(request, 403, _message(exc, "You do not have access."))
        except Exception:
            # Django's default 500 page carries X-Frame-Options, so the iframe would only show
            # "refused to connect". Keep the debug page in DEBUG; otherwise answer inside the frame.
            if settings.DEBUG:
                raise
            logger.exception("Unexpected error in embed view %s", type(self).__name__)
            return self.render_embed_error(request, 500, "Unexpected error.")

    def _read_payload(self, token: str) -> dict:
        """Read the launch payload for ``token`` using :attr:`allowed_modes`.

        :param token: token from the URL.
        :return: payload dict.
        :raises LaunchTokenInvalid: when invalid.
        """
        return read_launch_token(token, allowed_modes=self.allowed_modes)

    @staticmethod
    def _load_user(payload: dict):
        """Re-fetch the user named by ``payload['user_id']``.

        :param payload: launch payload.
        :return: the active user, or ``None`` when absent, unknown or inactive.
        """
        user_id = payload.get("user_id")
        if not user_id:
            return None
        user = get_user_model()._default_manager.filter(pk=user_id).first()
        return user if user is not None and user.is_active else None

    def render_embed_error(self, request, status: int, detail: str):
        """Render the embeddable error page.

        :param request: current request.
        :param status: HTTP status (404/403/500).
        :param detail: short technical hint (must not contain the token).
        :return: ``HttpResponse`` with ``xframe_options_exempt`` set.
        """
        response = render(request, self.error_template, {"status": status, "detail": detail}, status=status)
        response.xframe_options_exempt = True
        return response


def _message(exc: Exception, default: str) -> str:
    """Message of an exception, or a default when empty.

    :param exc: the exception.
    :param default: fallback text.
    :return: text for the error page.
    """
    return str(exc) or default


def issue_launch_url(request, url_name: str, payload: dict, *, mode: str, ttl: int | None = None) -> str:
    """Issue a launch token and build the absolute URL of the embed view.

    :param request: current request (used for scheme and host).
    :param url_name: URL name of the embed view; its pattern must take a ``token`` kwarg.
    :param payload: launch payload (see :func:`hub_embed.tokens.issue_launch_token`).
    :param mode: token mode.
    :param ttl: optional lifetime in seconds.
    :return: absolute URL.
    """
    token = issue_launch_token(payload, mode=mode, ttl=ttl)
    return request.build_absolute_uri(reverse(url_name, kwargs={"token": token}))
