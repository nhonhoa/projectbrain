"""System checks for hub_embed settings."""

from django.conf import settings
from django.core.checks import Warning, register

from hub_embed import conf

LOCMEM_BACKEND = "django.core.cache.backends.locmem.LocMemCache"
FILEBASED_BACKEND = "django.core.cache.backends.filebased.FileBasedCache"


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
            hint="Point HUB_EMBED_CACHE_ALIAS at a shared cache (Redis, Memcached, database).",
            id="hub_embed.W001",
        )
    ]


@register()
def check_cache_claim_atomic(app_configs, **kwargs):
    """W004: the payload cache is FileBasedCache, whose ``add()`` is check-then-write, so single-use tokens
    (``consume=True``) can be used twice by concurrent requests.

    :return: list of warnings.
    """
    config = settings.CACHES.get(conf.cache_alias(), {})
    if config.get("BACKEND") != FILEBASED_BACKEND:
        return []
    return [
        Warning(
            f"Cache '{conf.cache_alias()}' is FileBasedCache: its add() is not atomic, so a single-use "
            "launch token (consume=True) can be accepted by two concurrent requests.",
            hint="Point HUB_EMBED_CACHE_ALIAS at Redis, Memcached or the database cache.",
            id="hub_embed.W004",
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


@register()
def check_sso_sdk(app_configs, **kwargs):
    """W003: a verifier of ``hub_embed.contrib.oidc_sdk`` is in use but no SSO SDK is named.

    :return: list of warnings.
    """
    if getattr(settings, "SSO_ENABLED", True) is False:
        return []
    uses_contrib = any(
        path.startswith("hub_embed.contrib.oidc_sdk.")
        for path in (conf.verifier_path(), conf.claims_verifier_path())
    )
    if not uses_contrib or getattr(settings, "HUB_EMBED_SSO_SDK_TOKENS", ""):
        return []
    return [
        Warning(
            "hub_embed verifies SSO tokens with hub_embed.contrib.oidc_sdk, but HUB_EMBED_SSO_SDK_TOKENS is "
            "not set: every embed launch that needs SSO fails with sso_unavailable.",
            hint="Set HUB_EMBED_SSO_SDK_TOKENS (and HUB_EMBED_SSO_SDK_BACKEND for provisioning) to your SSO "
            "SDK, or point HUB_EMBED_SSO_VERIFIER / HUB_EMBED_SSO_CLAIMS_VERIFIER at your own callables.",
            id="hub_embed.W003",
        )
    ]
