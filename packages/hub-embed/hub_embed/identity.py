"""Resolve the SSO user behind an embed launch request through a pluggable verifier."""

import hashlib

from django.contrib.auth import get_user_model
from django.utils.module_loading import import_string

from hub_embed import conf
from hub_embed.errors import (
    SSO_REQUIRED,
    SSO_TOKEN_DENIED,
    TOKEN_IN_QUERY,
    EmbedLaunchError,
    SsoIdentityError,
)

SSO_TOKEN_FIELD = "sso_access_token"
IDENTITY_CACHE_TTL = 60
IDENTITY_CACHE_PREFIX = "hub_embed:sso-user:"


def read_sso_token(data, query_params) -> str:
    """Read the SSO access token from the request body.

    :param data: request body (dict-like, e.g. ``request.data``).
    :param query_params: query string (dict-like) or ``None``; a token in it is rejected because URLs end
        up in logs and browser history.
    :return: the stripped token, or an empty string when absent.
    :raises EmbedLaunchError: 400 ``sso_token_in_query`` when the token is in the query string.
    """
    if query_params is not None and SSO_TOKEN_FIELD in query_params:
        raise EmbedLaunchError(
            f"{SSO_TOKEN_FIELD} must be sent in the request body, not in the query string.",
            status_code=400,
            error_code=TOKEN_IN_QUERY,
        )
    return str(data.get(SSO_TOKEN_FIELD) or "").strip()


def _identity_cache_key(access_token: str, external_user_id: str) -> str:
    """Cache key from sha256 of the token and external id (the raw token is never stored).

    :param access_token: SSO access token.
    :param external_user_id: caller-claimed external id (part of the key so a mismatch is re-verified).
    :return: cache key.
    """
    digest = hashlib.sha256(f"{access_token}\0{external_user_id}".encode()).hexdigest()
    return IDENTITY_CACHE_PREFIX + digest


def verify_sso_token(access_token: str, *, external_user_id: str = ""):
    """Verify a token with the configured verifier, caching the result for 60 seconds.

    :param access_token: non-empty SSO access token.
    :param external_user_id: optional id the caller claims; passed to the verifier.
    :return: an active user.
    :raises EmbedLaunchError: verifier rejected the token (its status/code), or the user is inactive (403).
    """
    cache = conf.get_cache()
    user_model = get_user_model()
    key = _identity_cache_key(access_token, external_user_id)
    user = None
    cached_pk = cache.get(key)
    if cached_pk:
        user = user_model._default_manager.filter(pk=cached_pk).first()
    if user is None:
        verifier = import_string(conf.verifier_path())
        try:
            user = verifier(access_token, external_user_id=external_user_id)
        except SsoIdentityError as exc:
            raise EmbedLaunchError(str(exc), status_code=exc.status_code, error_code=exc.error_code) from exc
        if user is None:
            raise EmbedLaunchError("SSO account is not allowed.", 403, SSO_TOKEN_DENIED)
        cache.set(key, user.pk, timeout=IDENTITY_CACHE_TTL)
        user = user_model._default_manager.get(pk=user.pk)
    if not user.is_active:
        raise EmbedLaunchError("Account is disabled.", 403, SSO_TOKEN_DENIED)
    return user


def resolve_embed_user(data, query_params, *, require_sso=True):
    """Resolve the embedding user from the request body.

    :param data: request body (dict-like); may carry ``sso_access_token`` and ``external_user_id``.
    :param query_params: query string (dict-like) or ``None``.
    :param require_sso: when True a missing token is an error; when False it yields ``None`` (anonymous).
    :return: an active user, or ``None`` (only when there is no token and ``require_sso`` is False).
    :raises EmbedLaunchError: 400 token in query, 403 ``sso_required`` when required and missing, or the
        verifier's 401/403/503 error.
    """
    access_token = read_sso_token(data, query_params)
    if not access_token:
        if require_sso:
            raise EmbedLaunchError(
                f"{SSO_TOKEN_FIELD} is required for this launch.",
                status_code=403,
                error_code=SSO_REQUIRED,
            )
        return None
    external_user_id = str(data.get("external_user_id") or "").strip()
    return verify_sso_token(access_token, external_user_id=external_user_id)
