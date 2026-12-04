"""System checks for hub_embed settings."""

from django.conf import settings
from django.core.checks import Warning, register

from hub_embed import conf

LOCMEM_BACKEND = "django.core.cache.backends.locmem.LocMemCache"


@register()
def check_cache_backend(app_configs, **kwargs):
    """W001: the payload cache is per-process LocMemCache while DEBUG is off.

    :return: list of warnings.
    """
    if settings.DEBUG:
        return []
    config = settings.CACHES.get(conf.cache_alias(), {})
    if config.get("BACKEND") != LOCMEM_BACKEND:
        return []
    return [
        Warning(
            f"Cache '{conf.cache_alias()}' is LocMemCache: launch tokens are lost on restart and not "
            "shared across worker processes.",
            hint="Point HUB_EMBED_CACHE_ALIAS at a shared cache (Redis, database, file-based).",
            id="hub_embed.W001",
        )
    ]


@register()
def check_cookie_settings(app_configs, **kwargs):
    """W002: informational, session cookies are not cross-site capable (needed by session-based embeds).

    :return: list of warnings.
    """
    if str(getattr(settings, "SESSION_COOKIE_SAMESITE", "Lax")) == "None" and getattr(
        settings, "SESSION_COOKIE_SECURE", False
    ):
        return []
    return [
        Warning(
            "SESSION_COOKIE_SAMESITE is not 'None' or SESSION_COOKIE_SECURE is off.",
            hint="Only matters if embedded pages rely on the Django session; token-based embeds do not.",
            id="hub_embed.W002",
        )
    ]
