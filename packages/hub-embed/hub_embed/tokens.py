"""Opaque launch tokens: a signed random session id; the payload lives server-side in the cache.

Django implementation of :mod:`hub_embed.core.tokens`: the store is the Django cache
(``HUB_EMBED_CACHE_ALIAS``) and the signer is ``django.core.signing`` with ``HUB_EMBED_TOKEN_SALT``.
"""

from collections.abc import Iterable

from django.core import signing

from hub_embed import conf
from hub_embed.core import tokens as core

CACHE_KEY_PREFIX = "hub_embed:session:"
CLAIM_KEY_PREFIX = "hub_embed:claimed:"


class LaunchTokenInvalid(signing.BadSignature, core.LaunchTokenInvalid):
    """The token is malformed, tampered, expired, unknown to the cache, or not valid for this mode."""


def _cache_key(session_id: str) -> str:
    """Cache key of one launch session.

    :param session_id: random session id.
    :return: cache key string.
    """
    return f"{CACHE_KEY_PREFIX}{session_id}"


class DjangoCacheLaunchStore:
    """:class:`hub_embed.core.LaunchStore` over the configured Django cache."""

    def set(self, session_id: str, payload: dict, ttl: int) -> None:
        conf.get_cache().set(_cache_key(session_id), payload, timeout=ttl)

    def get(self, session_id: str) -> dict | None:
        return conf.get_cache().get(_cache_key(session_id))

    def delete(self, session_id: str) -> None:
        conf.get_cache().delete(_cache_key(session_id))

    def claim(self, session_id: str, ttl: int) -> bool:
        """``cache.add`` of a marker key. Atomic on Redis (``SET NX``), Memcached (``add``), the database
        cache (unique key) and LocMemCache (one process only); NOT on FileBasedCache (check-then-write)."""
        return bool(conf.get_cache().add(f"{CLAIM_KEY_PREFIX}{session_id}", 1, timeout=ttl))


class DjangoSigner:
    """:class:`hub_embed.core.Signer` over ``django.core.signing`` with ``HUB_EMBED_TOKEN_SALT``."""

    def dumps(self, obj: dict) -> str:
        return signing.dumps(obj, salt=conf.token_salt())

    def loads(self, token: str) -> dict:
        return signing.loads(token, salt=conf.token_salt())


def issue_launch_token(payload: dict, *, mode: str, ttl: int | None = None) -> str:
    """Store ``payload`` in the cache and return the signed opaque token for it.

    The token carries only a random session id, so the payload (user id, ...) never reaches the browser.

    :param payload: JSON/pickle-able dict; a ``mode`` key is added (overwriting any existing one).
    :param mode: the view family this token may open, checked by :func:`read_launch_token`.
    :param ttl: lifetime in seconds, default ``HUB_EMBED_TOKEN_TTL``.
    :return: token string safe for a URL path segment.
    """
    lifetime = int(ttl) if ttl else conf.token_ttl()
    return core.issue_launch_token(DjangoCacheLaunchStore(), DjangoSigner(), payload, mode=mode, ttl=lifetime)


def read_launch_token(token: str, *, allowed_modes: Iterable[str], consume: bool = False) -> dict:
    """Verify a launch token and return its server-side payload.

    :param token: token produced by :func:`issue_launch_token`.
    :param allowed_modes: modes this view accepts; any other mode is rejected.
    :param consume: True = single use (the payload is deleted once read; claimed with ``cache.add`` so only
        one of several concurrent requests wins; a wrong-mode request does not burn the token).
    :return: the payload dict (includes ``mode``).
    :raises LaunchTokenInvalid: bad signature, expired, cache session missing, or wrong mode.
    """
    try:
        return core.read_launch_token(
            DjangoCacheLaunchStore(), DjangoSigner(), token, allowed_modes=allowed_modes, consume=consume
        )
    except core.LaunchTokenInvalid as exc:
        raise LaunchTokenInvalid(str(exc)) from exc
