"""Opaque launch tokens: a signed random session id; the payload lives server-side in the cache."""

from collections.abc import Iterable
from uuid import uuid4

from django.core import signing

from hub_embed import conf

CACHE_KEY_PREFIX = "hub_embed:session:"


class LaunchTokenInvalid(signing.BadSignature):
    """The token is malformed, tampered, expired, unknown to the cache, or not valid for this mode."""


def _cache_key(session_id: str) -> str:
    """Cache key of one launch session.

    :param session_id: random session id.
    :return: cache key string.
    """
    return f"{CACHE_KEY_PREFIX}{session_id}"


def issue_launch_token(payload: dict, *, mode: str, ttl: int | None = None) -> str:
    """Store ``payload`` in the cache and return the signed opaque token for it.

    The token carries only a random session id, so the payload (user id, ...) never reaches the browser.

    :param payload: JSON/pickle-able dict; a ``mode`` key is added (overwriting any existing one).
    :param mode: the view family this token may open, checked by :func:`read_launch_token`.
    :param ttl: lifetime in seconds, default ``HUB_EMBED_TOKEN_TTL``.
    :return: token string safe for a URL path segment.
    """
    lifetime = int(ttl) if ttl else conf.token_ttl()
    session_id = uuid4().hex
    conf.get_cache().set(_cache_key(session_id), {**payload, "mode": mode}, timeout=lifetime)
    return signing.dumps({"session_id": session_id, "ttl": lifetime}, salt=conf.token_salt())


def read_launch_token(token: str, *, allowed_modes: Iterable[str]) -> dict:
    """Verify a launch token and return its server-side payload.

    :param token: token produced by :func:`issue_launch_token`.
    :param allowed_modes: modes this view accepts; any other mode is rejected.
    :return: the payload dict (includes ``mode``).
    :raises LaunchTokenInvalid: bad signature, expired, cache session missing, or wrong mode.
    """
    try:
        data = signing.loads(token, salt=conf.token_salt())
    except signing.BadSignature as exc:
        raise LaunchTokenInvalid(str(exc)) from exc
    session_id = data.get("session_id", "") if isinstance(data, dict) else ""
    if not session_id:
        raise LaunchTokenInvalid("Launch session id is invalid.")
    payload = conf.get_cache().get(_cache_key(session_id))
    if not payload:
        raise LaunchTokenInvalid("Launch session expired or does not exist.")
    if payload.get("mode") not in set(allowed_modes):
        raise LaunchTokenInvalid("Launch token mode is not valid for this view.")
    return payload
