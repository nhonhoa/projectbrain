"""Verify the caller's SSO access token without Django and without creating a user.

The provider app (any framework) receives ``sso_access_token`` in the launch API body from an already
authenticated calling service, and checks it with the SSO SDK's token verifier that trusts ONLY
the caller's OIDC client. The SDK is not imported here: any object with
``verify(token, *, require_client_code)`` returning ``VerifiedUserToken``-like results and
raising errors with a ``code`` attribute works.
"""

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from hub_embed.errors import (
    SSO_CALLER_UNKNOWN,
    SSO_IDP_UNAVAILABLE,
    SSO_REQUIRED,
    SSO_TOKEN_DENIED,
    SSO_TOKEN_INVALID,
    SSO_UNAVAILABLE,
    SSO_WRONG_CLIENT,
    TOKEN_IN_QUERY,
    EmbedLaunchError,
)

logger = logging.getLogger(__name__)

SSO_TOKEN_FIELD = "sso_access_token"
TEST_TOKEN_PREFIX = "test-sso:"
CLAIMS_CACHE_TTL = 60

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


@dataclass(frozen=True)
class VerifiedClaims:
    """Claims of a token verified for a calling client, without any local user.

    Attributes:
        claims: verified claims (token payload overlaid with userinfo: ``sub``, ``allowed_client_codes``...).
        client_code: the caller's client code the token was checked against.
        subject: the token ``sub`` (also :attr:`sub`).
    """

    claims: dict
    client_code: str
    subject: str

    @property
    def sub(self) -> str:
        """The token subject."""
        return self.subject

    @property
    def username(self) -> str:
        """``preferred_username`` claim, or ``""``."""
        return str(self.claims.get("preferred_username") or "")

    @property
    def azp(self) -> str:
        """OIDC client the token was issued to (``azp`` claim), or ``""``."""
        return str(self.claims.get("azp") or "")


class ClaimsCache(Protocol):
    """Minimal cache: ``get(key)`` -> value or ``None``; ``set(key, value, ttl)``."""

    def get(self, key: str) -> Any: ...

    def set(self, key: str, value: Any, ttl: int) -> None: ...


class MemoryTTLCache:
    """Small thread-safe in-process cache with expiry and a size bound."""

    def __init__(self, max_size: int = 2048, clock: Callable[[], float] = time.monotonic):
        self._max = max_size
        self._clock = clock
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any:
        with self._lock:
            hit = self._data.get(key)
            if hit is None or hit[0] <= self._clock():
                self._data.pop(key, None)
                return None
            return hit[1]

    def set(self, key: str, value: Any, ttl: int) -> None:
        now = self._clock()
        with self._lock:
            if len(self._data) >= self._max:
                for k in [k for k, v in self._data.items() if v[0] <= now]:
                    self._data.pop(k, None)
                if len(self._data) >= self._max:
                    self._data.pop(next(iter(self._data)), None)
            self._data[key] = (now + ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


DEFAULT_CLAIMS_CACHE = MemoryTTLCache()


def read_sso_token(body, query) -> str:
    """Read the SSO access token from the request body.

    :param body: request body (dict-like: parsed JSON, form, DRF ``request.data``).
    :param query: query string (dict-like, e.g. ``request.query_params``) or ``None``; a token in it is
        rejected because URLs end up in logs and browser history.
    :return: the stripped token, or an empty string when absent.
    :raises EmbedLaunchError: 400 ``sso_token_in_query`` when the token is in the query string.
    """
    if query is not None and SSO_TOKEN_FIELD in query:
        raise EmbedLaunchError(
            f"{SSO_TOKEN_FIELD} must be sent in the request body, not in the query string.",
            status_code=400,
            error_code=TOKEN_IN_QUERY,
        )
    if not body:
        return ""
    return str(body.get(SSO_TOKEN_FIELD) or "").strip()


def _caller_client_id(verifier, caller_client_id: str | None) -> str:
    """The OIDC client id the token must be issued to.

    :return: ``caller_client_id``, or the only client the verifier trusts.
    :raises EmbedLaunchError: 401 ``sso_unavailable`` when it cannot be told (fail closed, misconfiguration).
    """
    if caller_client_id:
        return str(caller_client_id)
    clients = getattr(verifier, "clients", None)
    if isinstance(clients, dict) and len(clients) == 1:
        return str(next(iter(clients)))
    logger.error("verify_caller_claims: pass caller_client_id or a verifier trusting exactly one client.")
    raise EmbedLaunchError("SSO is unavailable in this app.", 401, SSO_UNAVAILABLE)


def _cache_key(access_token: str, caller_client_code: str, client_id: str) -> str:
    """sha256 of (token, caller code, client id); the raw token is never stored."""
    raw = f"{access_token}\0{caller_client_code}\0{client_id}"
    return "hub_embed:caller-claims:" + hashlib.sha256(raw.encode()).hexdigest()


def verify_caller_claims(access_token: str, *, caller_client_code: str, verifier,
                         caller_client_id: str | None = None,
                         cache: ClaimsCache | None = DEFAULT_CLAIMS_CACHE,
                         allow_test_tokens: bool = False) -> VerifiedClaims:
    """Verify an SSO access token for a calling client; no user is created or looked up.

    The token must be issued to the caller's OIDC client (``azp``) and its user must be granted
    ``caller_client_code`` (``allowed_client_codes``). Successful results are cached 60 s per
    (sha256 of token, caller code, client id); errors are not cached.

    :param access_token: the token from the launch API body (see :func:`read_sso_token`).
    :param caller_client_code: client code of the already-authenticated calling service, chosen by the
        provider app (e.g. from its API key). Never take it from the request body, query or headers.
    :param verifier: the SDK's token verifier (e.g. a ``UserTokenVerifier``) trusting ONLY the
        caller's client, e.g.
        ``UserTokenVerifier(sso_url, [TrustedClient(caller_cid, slug)])``. Create it once and reuse it.
    :param caller_client_id: OIDC client id of the caller; default: the verifier's only trusted client.
    :param cache: result cache; ``None`` disables it. Default: an in-process cache.
    :param allow_test_tokens: accept fake ``test-sso:<sub>`` tokens (claims ``sub`` and
        ``allowed_client_codes=[caller_client_code]``). Never in production.
    :return: :class:`VerifiedClaims`.
    :raises EmbedLaunchError: 403 ``sso_caller_unknown`` (no caller code), ``sso_required`` (no token),
        ``sso_wrong_client``, ``sso_token_denied``; 401 ``sso_token_invalid`` (also expired),
        ``sso_unavailable``; 503 ``sso_idp_unavailable``.
    """
    caller_client_code = str(caller_client_code or "").strip()
    if not caller_client_code:
        raise EmbedLaunchError("The calling client is not identified.", 403, SSO_CALLER_UNKNOWN)
    access_token = str(access_token or "").strip()
    if not access_token:
        raise EmbedLaunchError(f"{SSO_TOKEN_FIELD} is required for this launch.", 403, SSO_REQUIRED)

    if access_token.startswith(TEST_TOKEN_PREFIX):
        if not allow_test_tokens:
            raise EmbedLaunchError("Invalid or expired access token.", 401, SSO_TOKEN_INVALID)
        sub = access_token[len(TEST_TOKEN_PREFIX):].strip()
        if not sub:
            raise EmbedLaunchError("Test token: empty sub.", 403, SSO_TOKEN_DENIED)
        logger.warning("Using a FAKE test SSO token for caller %s (test only).", caller_client_code)
        claims = {"sub": sub, "allowed_client_codes": [caller_client_code]}
        return VerifiedClaims(claims, caller_client_code, sub)

    client_id = _caller_client_id(verifier, caller_client_id)
    key = _cache_key(access_token, caller_client_code, client_id)
    cached = cache.get(key) if cache is not None else None
    if isinstance(cached, dict) and cached.get("sub"):
        return VerifiedClaims(dict(cached), caller_client_code, str(cached["sub"]))

    try:
        verified = verifier.verify(access_token, require_client_code=caller_client_code)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if isinstance(code, str) and code in CALLER_SDK_ERROR_MAP:
            status, error_code = CALLER_SDK_ERROR_MAP[code]
            raise EmbedLaunchError(f"Access token rejected ({code}).", status, error_code) from exc
        # Fail closed: an unexpected verifier error never lets the token through.
        logger.exception("SSO verifier failed for caller %s", caller_client_code)
        raise EmbedLaunchError("SSO is unavailable in this app.", 401, SSO_UNAVAILABLE) from exc

    # Defense in depth: the verifier should already only accept the caller's client.
    payload = dict(getattr(verified, "claims", None) or {})
    azp = payload.get("azp")
    if getattr(verified, "client_id", None) != client_id or (azp and azp != client_id):
        raise EmbedLaunchError("Access token was not issued to the calling client.", 403, SSO_WRONG_CLIENT)
    claims = {**payload, **dict(getattr(verified, "userinfo", None) or {})}
    subject = str(getattr(verified, "sub", "") or claims.get("sub") or "")
    if not subject:
        raise EmbedLaunchError("Access token has no subject.", 401, SSO_TOKEN_INVALID)
    claims["sub"] = subject
    ttl = CLAIMS_CACHE_TTL
    exp = getattr(verified, "expires_at", None) or payload.get("exp")
    if isinstance(exp, (int, float)):
        ttl = min(ttl, int(exp - time.time()))  # never cache past the token's expiry
    if cache is not None and ttl >= 1:
        cache.set(key, dict(claims), ttl)
    return VerifiedClaims(claims, caller_client_code, subject)
