"""Resolve the SSO user behind an embed launch request through a pluggable verifier."""

import hashlib
import logging
from dataclasses import dataclass, field

from django.contrib.auth import get_user_model
from django.utils.module_loading import import_string

from hub_embed import conf
from hub_embed.errors import (
    SSO_CALLER_UNKNOWN,
    SSO_REQUIRED,
    SSO_TOKEN_DENIED,
    SSO_TOKEN_INVALID,
    SSO_UNAVAILABLE,
    TOKEN_IN_QUERY,
    EmbedLaunchError,
    SsoIdentityError,
)

SSO_TOKEN_FIELD = "sso_access_token"
IDENTITY_CACHE_TTL = 60
IDENTITY_CACHE_PREFIX = "hub_embed:sso-identity:"
CLAIMS_ATTR = "sso_claims"
CALLER_CACHE_PREFIX = "hub_embed:sso-caller-claims:"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmbedIdentity:
    """A verified embedding user and the SSO claims of the token that identified them.

    Provisioning outside a browser login has no session, so anything the app keeps there (data scope, roles)
    must be read from ``claims``. ``claims`` is empty when the verifier provides none.
    """

    user: object
    claims: dict = field(default_factory=dict)


@dataclass(frozen=True)
class VerifiedClaims:
    """Claims of a token verified for a calling client, without any local user.

    Attributes:
        claims: verified token claims (``sub``, ``allowed_client_codes``, data-scope claims...).
        client_code: the caller's client code the token was checked against.
        subject: the token ``sub``.
    """

    claims: dict
    client_code: str
    subject: str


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
    """Like :func:`verify_sso_identity`, returning only the user."""
    return verify_sso_identity(access_token, external_user_id=external_user_id).user


def verify_sso_identity(access_token: str, *, external_user_id: str = "") -> EmbedIdentity:
    """Verify a token with the configured verifier, caching the result for 60 seconds.

    A verifier exposes the token claims by setting ``sso_claims`` (a dict) on the user it returns.

    :param access_token: non-empty SSO access token.
    :param external_user_id: optional id the caller claims; passed to the verifier.
    :return: identity with an active user.
    :raises EmbedLaunchError: verifier rejected the token (its status/code), or the user is inactive (403).
    """
    cache = conf.get_cache()
    user_model = get_user_model()
    key = _identity_cache_key(access_token, external_user_id)
    user = None
    claims = {}
    cached = cache.get(key)
    if cached:
        user = user_model._default_manager.filter(pk=cached["pk"]).first()
        claims = cached["claims"]
    if user is None:
        verifier = import_string(conf.verifier_path())
        try:
            user = verifier(access_token, external_user_id=external_user_id)
        except SsoIdentityError as exc:
            raise EmbedLaunchError(str(exc), status_code=exc.status_code, error_code=exc.error_code) from exc
        if user is None:
            raise EmbedLaunchError("SSO account is not allowed.", 403, SSO_TOKEN_DENIED)
        claims = dict(getattr(user, CLAIMS_ATTR, None) or {})
        cache.set(key, {"pk": user.pk, "claims": claims}, timeout=IDENTITY_CACHE_TTL)
        user = user_model._default_manager.get(pk=user.pk)
    if not user.is_active:
        raise EmbedLaunchError("Account is disabled.", 403, SSO_TOKEN_DENIED)
    return EmbedIdentity(user, claims)


def resolve_embed_user(data, query_params, *, require_sso=True):
    """Like :func:`resolve_embed_identity`, returning only the user (or ``None``)."""
    identity = resolve_embed_identity(data, query_params, require_sso=require_sso)
    return identity.user if identity else None


def resolve_embed_identity(data, query_params, *, require_sso=True):
    """Resolve the embedding user and their claims from the request body.

    :param data: request body (dict-like); may carry ``sso_access_token`` and ``external_user_id``.
    :param query_params: query string (dict-like) or ``None``.
    :param require_sso: when True a missing token is an error; when False it yields ``None`` (anonymous).
    :return: :class:`EmbedIdentity`, or ``None`` (only when there is no token and ``require_sso`` is False).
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
    return verify_sso_identity(access_token, external_user_id=external_user_id)


def _caller_cache_key(access_token: str, caller_client_code: str, verifier_path: str) -> str:
    """Cache key from sha256 of the token, the caller client code and the verifier path.

    :param access_token: SSO access token (never stored raw).
    :param caller_client_code: caller's client code: the same token for another client must be re-verified.
    :param verifier_path: dotted path of the claims verifier (a different verifier may decide differently).
    :return: cache key.
    """
    raw = f"{access_token}\0{caller_client_code}\0{verifier_path}"
    return CALLER_CACHE_PREFIX + hashlib.sha256(raw.encode()).hexdigest()


def verify_caller_token(data, query_params, *, caller_client_code: str) -> VerifiedClaims:
    """Verify the SSO token in the request body for a calling client, without provisioning a user.

    For callers whose end users are granted the caller's SSO client, not this app's. The token must be issued
    to the caller's client (bound to it, e.g. by ``azp``) and the user must have access to that client; the
    configured claims verifier (``HUB_EMBED_SSO_CLAIMS_VERIFIER``) decides both. Successful results are cached
    60 s per (token, caller client code, verifier); errors are not cached.

    :param data: request body (dict-like) carrying ``sso_access_token``.
    :param query_params: query string (dict-like) or ``None``; a token there is rejected.
    :param caller_client_code: client code of the already-authenticated calling service, chosen by the
        provider app (e.g. from its API key). Never take it from the request body, query or headers.
    :return: :class:`VerifiedClaims`.
    :raises EmbedLaunchError: 400 ``sso_token_in_query``; 403 ``sso_caller_unknown`` (no caller code),
        ``sso_required`` (no token), ``sso_wrong_client``, ``sso_token_denied``; 401 ``sso_token_invalid``,
        ``sso_unavailable``; 503 ``sso_idp_unavailable``.
    """
    caller_client_code = str(caller_client_code or "").strip()
    if not caller_client_code:
        raise EmbedLaunchError("The calling client is not identified.", 403, SSO_CALLER_UNKNOWN)
    access_token = read_sso_token(data, query_params)
    if not access_token:
        raise EmbedLaunchError(f"{SSO_TOKEN_FIELD} is required for this launch.", 403, SSO_REQUIRED)

    verifier_path = conf.claims_verifier_path()
    cache = conf.get_cache()
    key = _caller_cache_key(access_token, caller_client_code, verifier_path)
    cached = cache.get(key)
    if isinstance(cached, dict) and cached.get("sub"):
        return VerifiedClaims(dict(cached), caller_client_code, str(cached["sub"]))

    try:
        verifier = import_string(verifier_path)
        claims = verifier(access_token, caller_client_code=caller_client_code)
    except SsoIdentityError as exc:
        raise EmbedLaunchError(str(exc), status_code=exc.status_code, error_code=exc.error_code) from exc
    except Exception as exc:  # fail closed: an unexpected verifier error never lets the token through
        logger.exception("SSO claims verifier %s failed", verifier_path)
        raise EmbedLaunchError("SSO is unavailable in this app.", 401, SSO_UNAVAILABLE) from exc
    if not isinstance(claims, dict) or not claims:
        raise EmbedLaunchError("SSO account is not allowed.", 403, SSO_TOKEN_DENIED)
    subject = str(claims.get("sub") or "")
    if not subject:
        raise EmbedLaunchError("Access token has no subject.", 401, SSO_TOKEN_INVALID)
    claims = dict(claims)
    cache.set(key, claims, timeout=IDENTITY_CACHE_TTL)
    return VerifiedClaims(claims, caller_client_code, subject)
