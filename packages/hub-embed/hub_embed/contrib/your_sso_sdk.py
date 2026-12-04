"""Verifier adapter for the ``your_sso_sdk`` SDK >= 0.7.0 (optional; the SDK is imported lazily).

:func:`verify_and_provision` (default ``HUB_EMBED_SSO_VERIFIER``) has two steps, as in a normal SSO login:

1. verify the access token with ``your_sso_sdk.user_token.verify_user_token``: it must be a JWT issued to the
   app's own client or a trusted client (checked before any network call), with a valid issuer, not expired,
   and a matching ``sub`` from userinfo;
2. provision the user through ``YourOIDCBackend.get_or_create_user`` (client gate, group mapping,
   authentication callback), pre-loading the userinfo already fetched in step 1.

:func:`verify_caller_claims` (default ``HUB_EMBED_SSO_CLAIMS_VERIFIER``) only verifies: the SDK is given the
caller's client as the ONLY trusted client (so a token issued to any other client fails with ``wrong_client``
before any network call) and ``require_client_code`` = the caller's client code; no user is provisioned.

Settings:

- ``HUB_EMBED_SSO_TRUSTED_CLIENTS``: extra trusted OIDC client ids (list). The SDK already trusts the app's
  own client (``OIDC_RP_CLIENT_ID``) and ``SSO_TRUSTED_TOKEN_CLIENTS``, so no own-client setting is needed.
- ``HUB_EMBED_SSO_CLIENT_CODE``: client code the user must be granted (defaults to ``SSO_CLIENT_CODE``).
- ``HUB_EMBED_SSO_CALLER_CLIENTS``: for :func:`verify_caller_claims`, caller client code -> OIDC client id
  (``{"portal-app": "<client id>"}``) or ``{"client_id": ..., "slug": ...}``. Only listed callers are
  accepted, and only tokens issued to that caller's own client id.
- ``HUB_EMBED_SSO_TEST_TOKENS_ALLOWED`` (default False): accept ``test-sso:<sub>`` fake tokens. The user is
  found by ``HUB_EMBED_SSO_TEST_USER_LOOKUP`` (dotted path to ``(sub) -> User | None``; default: username
  equals ``sub``). Keep it off in production.
"""

import logging

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils.module_loading import import_string

from hub_embed.errors import (
    SSO_CALLER_UNKNOWN,
    SSO_IDP_UNAVAILABLE,
    SSO_TOKEN_DENIED,
    SSO_TOKEN_INVALID,
    SSO_UNAVAILABLE,
    SSO_WRONG_CLIENT,
    SsoIdentityError,
)

logger = logging.getLogger(__name__)

TEST_TOKEN_PREFIX = "test-sso:"

# SDK ``UserTokenError.code`` -> (HTTP status, hub_embed error code).
SDK_ERROR_MAP = {
    "token_invalid": (401, SSO_TOKEN_INVALID),
    "token_expired": (401, SSO_TOKEN_INVALID),
    "token_rejected": (401, SSO_TOKEN_INVALID),
    "wrong_client": (403, SSO_TOKEN_DENIED),
    "signed_token_required": (403, SSO_TOKEN_DENIED),
    "subject_mismatch": (403, SSO_TOKEN_DENIED),
    "no_client_permission": (403, SSO_TOKEN_DENIED),
    "idp_unavailable": (503, SSO_IDP_UNAVAILABLE),
    "not_configured": (401, SSO_UNAVAILABLE),
}
# Same for the caller-bound path, where a token of another client gets its own code.
CALLER_SDK_ERROR_MAP = {**SDK_ERROR_MAP, "wrong_client": (403, SSO_WRONG_CLIENT)}


def _test_tokens_allowed() -> bool:
    """Whether fake ``test-sso:`` tokens are enabled.

    :return: value of ``HUB_EMBED_SSO_TEST_TOKENS_ALLOWED`` (default False).
    """
    return bool(getattr(settings, "HUB_EMBED_SSO_TEST_TOKENS_ALLOWED", False))


def _default_test_user_lookup(sub: str):
    """Find the user whose username equals ``sub``.

    :param sub: subject from the fake token.
    :return: user or ``None``.
    """
    user_model = get_user_model()
    return user_model._default_manager.filter(**{user_model.USERNAME_FIELD: sub}).first()


def _resolve_test_token(access_token: str):
    """Resolve a fake ``test-sso:<sub>`` token (test environments only).

    :param access_token: the token.
    :return: a user, or ``None`` when the token is not a fake token.
    :raises SsoIdentityError: 401 when fake tokens are disabled; 403 when no user matches ``sub``.
    """
    if not access_token.startswith(TEST_TOKEN_PREFIX):
        return None
    if not _test_tokens_allowed():
        raise SsoIdentityError("Invalid or expired access token.", 401, SSO_TOKEN_INVALID)
    sub = access_token[len(TEST_TOKEN_PREFIX) :].strip()
    lookup_path = getattr(settings, "HUB_EMBED_SSO_TEST_USER_LOOKUP", "")
    lookup = import_string(lookup_path) if lookup_path else _default_test_user_lookup
    user = lookup(sub) if sub else None
    if user is None:
        raise SsoIdentityError("Test token: no user has this sub.", 403, SSO_TOKEN_DENIED)
    logger.warning("Using a FAKE test SSO token for user %s (test environments only).", user.get_username())
    return user


def _allowed_clients():
    """Trusted client list for the SDK verifier.

    :return: ``None`` (SDK default) when ``HUB_EMBED_SSO_TRUSTED_CLIENTS`` is empty, otherwise the SDK's
        trusted clients plus the configured extra client ids.
    """
    extra = list(getattr(settings, "HUB_EMBED_SSO_TRUSTED_CLIENTS", None) or [])
    if not extra:
        return None
    from your_sso_sdk.user_token import TrustedClient, trusted_clients

    return [*trusted_clients(), *(TrustedClient(str(cid)) for cid in extra)]


def _import_user_token():
    """Import the SDK token verifier, failing closed.

    :return: ``(UserTokenError, verify_user_token)`` from ``your_sso_sdk.user_token``.
    :raises SsoIdentityError: 401 ``sso_unavailable`` when SSO is disabled or the SDK is missing/too old
        (the log names the required version; the client gets a generic message).
    """
    if getattr(settings, "SSO_ENABLED", True) is False:
        raise SsoIdentityError("SSO is not enabled in this app.", 401, SSO_UNAVAILABLE)
    try:
        from your_sso_sdk.user_token import UserTokenError, verify_user_token
    except ImportError as exc:
        logger.error(
            "your_sso_sdk.user_token is unavailable (hub_embed needs your_sso_sdk >= 0.7.0): %s", exc
        )
        raise SsoIdentityError(
            "SSO is unavailable in this app.", 401, SSO_UNAVAILABLE
        ) from exc
    return UserTokenError, verify_user_token


def _verify_with_sdk(access_token: str):
    """Verify the token with the SDK.

    :param access_token: SSO access token.
    :return: the SDK's ``VerifiedUserToken``.
    :raises SsoIdentityError: mapped per :data:`SDK_ERROR_MAP`; 401 ``sso_unavailable`` when the SDK is not
        installed or SSO is disabled.
    """
    UserTokenError, verify_user_token = _import_user_token()
    code = getattr(settings, "HUB_EMBED_SSO_CLIENT_CODE", "") or getattr(settings, "SSO_CLIENT_CODE", "")
    try:
        return verify_user_token(
            access_token, allowed_clients=_allowed_clients(), require_client_code=code or None
        )
    except UserTokenError as exc:
        status, error_code = SDK_ERROR_MAP.get(exc.code, (401, SSO_TOKEN_INVALID))
        raise SsoIdentityError(f"Access token rejected ({exc.code}): {exc}", status, error_code) from exc


def _provision_with_sdk(access_token: str, verified):
    """Get or create the local user from an already verified token, as a normal SSO login.

    :param access_token: SSO access token.
    :param verified: result of :func:`_verify_with_sdk`; its userinfo is pre-loaded into the backend.
    :return: a user, or ``None`` when the SDK declines (client gate, callback...).
    :raises SsoIdentityError: 401 ``sso_unavailable`` (SSO not configured), 403 (denied), 401 (other).
    """
    from django.core.exceptions import ImproperlyConfigured, PermissionDenied, SuspiciousOperation
    from your_sso_sdk.auth_backend import YourOIDCBackend

    try:
        backend = YourOIDCBackend()
    except ImproperlyConfigured as exc:
        raise SsoIdentityError(f"SSO is not fully configured: {exc}", 401, SSO_UNAVAILABLE) from exc
    backend.request = None
    if verified.userinfo:
        backend._userinfo_cache = ((access_token, None), dict(verified.userinfo))
    try:
        return backend.get_or_create_user(access_token, None, {})
    except (PermissionDenied, SuspiciousOperation) as exc:
        raise SsoIdentityError(f"SSO account denied: {exc}", 403, SSO_TOKEN_DENIED) from exc
    except Exception as exc:
        logger.warning("Provisioning a user from the SSO access token failed: %s", exc)
        raise SsoIdentityError("Invalid or expired access token.", 401, SSO_TOKEN_INVALID) from exc


def verify_and_provision(access_token, *, external_user_id=""):
    """Default ``HUB_EMBED_SSO_VERIFIER``: verify an SSO access token and return the local user.

    :param access_token: SSO access token sent by the calling app.
    :param external_user_id: unused here (the SDK already checks ``sub``); callers needing an extra match
        should wrap this verifier.
    :return: the provisioned user, with the token userinfo claims in ``user.sso_claims``.
    :raises SsoIdentityError: token invalid (401), denied (403), SSO unavailable (401) or IdP down (503).
    """
    user = _resolve_test_token(access_token)
    if user is not None:
        return user
    verified = _verify_with_sdk(access_token)
    user = _provision_with_sdk(access_token, verified)
    if user is None:
        raise SsoIdentityError("This SSO account is not granted access to the app.", 403, SSO_TOKEN_DENIED)
    user.sso_claims = dict(verified.userinfo or {})
    return user


def _caller_trusted_client(caller_client_code: str):
    """The only trusted client for a caller: its entry in ``HUB_EMBED_SSO_CALLER_CLIENTS``.

    The slug comes from the entry, else from the SDK's trusted client with the same id, else the SDK derives
    it from the token issuer.

    :param caller_client_code: caller's client code.
    :return: ``your_sso_sdk.user_token.TrustedClient``.
    :raises SsoIdentityError: 403 ``sso_caller_unknown`` when the caller is not configured.
    """
    from your_sso_sdk.user_token import TrustedClient, trusted_clients

    entry = (getattr(settings, "HUB_EMBED_SSO_CALLER_CLIENTS", None) or {}).get(caller_client_code)
    if isinstance(entry, dict):
        client_id, slug = str(entry.get("client_id") or ""), str(entry.get("slug") or "") or None
    else:
        client_id, slug = str(entry or ""), None
    if not client_id:
        logger.warning("Caller client %r is not in HUB_EMBED_SSO_CALLER_CLIENTS.", caller_client_code)
        raise SsoIdentityError("The calling client is not allowed.", 403, SSO_CALLER_UNKNOWN)
    if slug is None:
        known = {tc.client_id: tc for tc in trusted_clients()}.get(client_id)
        slug = known.slug if known is not None else None
    return TrustedClient(client_id, slug)


def verify_caller_claims(access_token, *, caller_client_code):
    """Default ``HUB_EMBED_SSO_CLAIMS_VERIFIER``: verify a token for a calling client, no provisioning.

    :param access_token: SSO access token sent by the calling app.
    :param caller_client_code: client code of the authenticated caller (chosen by the provider app, never
        read from the request).
    :return: the verified claims (token payload overlaid with userinfo), always with ``sub``.
    :raises SsoIdentityError: 403 ``sso_caller_unknown`` (caller not configured), ``sso_wrong_client`` (token
        issued to another client), ``sso_token_denied`` (user lacks access to the caller's client); 401
        ``sso_token_invalid`` / ``sso_unavailable``; 503 ``sso_idp_unavailable``.
    """
    if access_token.startswith(TEST_TOKEN_PREFIX):
        if not _test_tokens_allowed():
            raise SsoIdentityError("Invalid or expired access token.", 401, SSO_TOKEN_INVALID)
        sub = access_token[len(TEST_TOKEN_PREFIX) :].strip()
        if not sub:
            raise SsoIdentityError("Test token: empty sub.", 403, SSO_TOKEN_DENIED)
        logger.warning(
            "Using a FAKE test SSO token for caller %s (test environments only).", caller_client_code
        )
        return {"sub": sub, "allowed_client_codes": [caller_client_code]}

    UserTokenError, verify_user_token = _import_user_token()
    client = _caller_trusted_client(caller_client_code)
    try:
        verified = verify_user_token(
            access_token, allowed_clients=[client], require_client_code=caller_client_code
        )
    except UserTokenError as exc:
        status, error_code = CALLER_SDK_ERROR_MAP.get(exc.code, (401, SSO_TOKEN_INVALID))
        raise SsoIdentityError(f"Access token rejected ({exc.code}): {exc}", status, error_code) from exc

    # Defense in depth on the verified result: the SDK already only accepted ``client``.
    payload = dict(getattr(verified, "claims", None) or {})
    azp = payload.get("azp")
    if getattr(verified, "client_id", None) != client.client_id or (azp and azp != client.client_id):
        raise SsoIdentityError("Access token was not issued to the calling client.", 403, SSO_WRONG_CLIENT)
    claims = {**payload, **dict(getattr(verified, "userinfo", None) or {})}
    claims["sub"] = str(getattr(verified, "sub", "") or claims.get("sub") or "")
    return claims
