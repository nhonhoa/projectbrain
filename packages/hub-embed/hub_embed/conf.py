"""Settings accessors (with defaults) for hub_embed."""

from django.conf import settings
from django.core.cache import caches

DEFAULT_TOKEN_TTL = 900
DEFAULT_TOKEN_SALT = "hub_embed.launch"
DEFAULT_CACHE_ALIAS = "default"
DEFAULT_VERIFIER = "hub_embed.contrib.your_sso_sdk.verify_and_provision"
DEFAULT_CLAIMS_VERIFIER = "hub_embed.contrib.your_sso_sdk.verify_caller_claims"


def token_ttl() -> int:
    """Launch token lifetime in seconds (``HUB_EMBED_TOKEN_TTL``, default 900).

    :return: TTL in seconds.
    """
    return int(getattr(settings, "HUB_EMBED_TOKEN_TTL", DEFAULT_TOKEN_TTL))


def token_salt() -> str:
    """Salt used to sign launch tokens (``HUB_EMBED_TOKEN_SALT``).

    :return: salt string.
    """
    return str(getattr(settings, "HUB_EMBED_TOKEN_SALT", DEFAULT_TOKEN_SALT))


def cache_alias() -> str:
    """Name of the cache that holds launch payloads (``HUB_EMBED_CACHE_ALIAS``).

    :return: cache alias.
    """
    return str(getattr(settings, "HUB_EMBED_CACHE_ALIAS", DEFAULT_CACHE_ALIAS))


def get_cache():
    """Cache backend used for payloads and identity results.

    :return: the Django cache object for :func:`cache_alias`.
    """
    return caches[cache_alias()]


def verifier_path() -> str:
    """Dotted path of the SSO verifier callable (``HUB_EMBED_SSO_VERIFIER``).

    :return: dotted path.
    """
    return str(getattr(settings, "HUB_EMBED_SSO_VERIFIER", DEFAULT_VERIFIER))


def claims_verifier_path() -> str:
    """Dotted path of the claims-only verifier (``HUB_EMBED_SSO_CLAIMS_VERIFIER``).

    :return: dotted path of ``(access_token, *, caller_client_code) -> dict``.
    """
    return str(getattr(settings, "HUB_EMBED_SSO_CLAIMS_VERIFIER", DEFAULT_CLAIMS_VERIFIER))
