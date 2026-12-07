"""Launch tokens without Django: a signed random session id; the payload lives in a pluggable store.

The token reaching the browser carries only ``{"session_id", "ttl"}`` signed by a :class:`Signer`; the payload
(user id, shop, ...) stays server-side in a :class:`LaunchStore` (database, Redis, ...). The Django app
(:mod:`hub_embed.tokens`) is one implementation over the Django cache and ``django.core.signing``.
"""

import base64
import hashlib
import hmac
import json
import threading
import time
import warnings
from collections.abc import Callable, Iterable
from typing import Any, Protocol
from uuid import uuid4

DEFAULT_TOKEN_TTL = 900
DEFAULT_TOKEN_SALT = "hub_embed.launch"


class LaunchTokenInvalid(Exception):
    """The token is malformed, tampered, expired, unknown to the store, or not valid for this mode."""


class NonAtomicConsumeWarning(UserWarning):
    """``consume=True`` on a store without ``claim()``: two concurrent requests with the same token can both
    succeed. Add ``claim()`` to the store; ``warnings.filterwarnings("error", category=...)`` fails closed."""


#: Seconds a claim marker outlives the token's own lifetime (clock skew between hosts sharing a cache).
CLAIM_TTL_MARGIN = 60


class LaunchStore(Protocol):
    """Server-side storage of launch payloads, keyed by the random session id."""

    def set(self, session_id: str, payload: dict, ttl: int) -> None:
        """Store ``payload`` for ``ttl`` seconds."""

    def get(self, session_id: str) -> dict | None:
        """Return the payload, or ``None`` when absent or expired."""

    def delete(self, session_id: str) -> None:
        """Remove the payload (no error when absent)."""

    def claim(self, session_id: str, ttl: int) -> bool:
        """Atomically mark the session as used; True only for the first caller, across every process sharing
        the store, for at least ``ttl`` seconds (Redis ``SET NX EX``, unique-key ``INSERT``, cache ``add``).

        Needed for ``consume=True`` to be race-free. A store without it still works, non-atomically, with a
        :class:`NonAtomicConsumeWarning`.
        """


class Signer(Protocol):
    """Signs the small token body. ``loads`` raises any exception for a bad or tampered token."""

    def dumps(self, obj: dict) -> str:
        """Sign ``obj`` into a URL-safe string."""

    def loads(self, token: str) -> dict:
        """Verify ``token`` and return the signed object."""


def _b64(data: bytes) -> str:
    """URL-safe base64 without padding."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    """Inverse of :func:`_b64`."""
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class HmacSigner:
    """Stdlib HMAC-SHA256 signer: ``<base64 json>.<base64 mac>``, URL-path safe.

    :param secret_key: application secret (at least 16 characters).
    :param salt: namespace so a signature made for another purpose with the same key is not accepted.
    :param max_age: optional extra limit in seconds on the token age (the store TTL is the main limit).
    """

    def __init__(self, secret_key: str | bytes, *, salt: str = DEFAULT_TOKEN_SALT, max_age: int | None = None,
                 clock: Callable[[], float] = time.time):
        key = secret_key.encode() if isinstance(secret_key, str) else bytes(secret_key)
        if len(key) < 16:
            raise ValueError("secret_key must be at least 16 characters")
        self._key = hashlib.sha256(salt.encode() + b"\0" + key).digest()
        self._max_age = max_age
        self._clock = clock

    def _mac(self, body: str) -> str:
        return _b64(hmac.new(self._key, body.encode("ascii"), hashlib.sha256).digest())

    def dumps(self, obj: dict) -> str:
        """Sign ``obj`` (JSON-able dict) with the current time."""
        raw = json.dumps({"d": obj, "t": int(self._clock())}, separators=(",", ":"), sort_keys=True)
        body = _b64(raw.encode())
        return f"{body}.{self._mac(body)}"

    def loads(self, token: str) -> dict:
        """Verify and decode.

        :raises LaunchTokenInvalid: bad format, bad signature or older than ``max_age``.
        """
        body, sep, mac = str(token or "").partition(".")
        if not sep or not body or not hmac.compare_digest(mac, self._mac(body)):
            raise LaunchTokenInvalid("Launch token signature is invalid.")
        try:
            data = json.loads(_unb64(body))
        except ValueError as exc:
            raise LaunchTokenInvalid("Launch token is malformed.") from exc
        if not isinstance(data, dict) or not isinstance(data.get("d"), dict):
            raise LaunchTokenInvalid("Launch token is malformed.")
        if self._max_age is not None and self._clock() - float(data.get("t") or 0) > self._max_age:
            raise LaunchTokenInvalid("Launch token expired.")
        return data["d"]


class MemoryLaunchStore:
    """In-process :class:`LaunchStore` with expiry. For tests and development only: payloads are lost on
    restart and not shared between worker processes. Production apps plug in a database or Redis store."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._data: dict[str, tuple[float, dict]] = {}
        self._claims: dict[str, float] = {}
        self._lock = threading.Lock()

    def set(self, session_id: str, payload: dict, ttl: int) -> None:
        with self._lock:
            self._data[session_id] = (self._clock() + ttl, dict(payload))

    def get(self, session_id: str) -> dict | None:
        with self._lock:
            hit = self._data.get(session_id)
            if hit is None:
                return None
            if hit[0] <= self._clock():
                self._data.pop(session_id, None)
                return None
            return dict(hit[1])

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._data.pop(session_id, None)

    def claim(self, session_id: str, ttl: int) -> bool:
        with self._lock:
            now = self._clock()
            self._claims = {sid: until for sid, until in self._claims.items() if until > now}
            if session_id in self._claims:
                return False
            self._claims[session_id] = now + ttl
            return True


def _claim_ttl(data: dict) -> int:
    """Lifetime of a claim marker: the token's signed lifetime plus a margin, so the marker never expires
    while the payload can still be read (the marker is set after the payload, with a longer TTL)."""
    try:
        ttl = int(data.get("ttl") or 0)
    except (TypeError, ValueError):
        ttl = 0
    return (ttl if ttl > 0 else DEFAULT_TOKEN_TTL) + CLAIM_TTL_MARGIN


def issue_launch_token(store: LaunchStore, signer: Signer, payload: dict, *, mode: str,
                       ttl: int = DEFAULT_TOKEN_TTL) -> str:
    """Store ``payload`` and return the signed opaque token for it.

    :param store: where the payload lives.
    :param signer: signs ``{"session_id", "ttl"}``.
    :param payload: dict the store can keep; a ``mode`` key is added (overwriting any existing one).
    :param mode: the view family this token may open, checked by :func:`read_launch_token`.
    :param ttl: lifetime in seconds.
    :return: token string safe for a URL path segment.
    """
    lifetime = int(ttl) if ttl else DEFAULT_TOKEN_TTL
    session_id = uuid4().hex
    store.set(session_id, {**payload, "mode": mode}, lifetime)
    return signer.dumps({"session_id": session_id, "ttl": lifetime})


def read_launch_token(store: LaunchStore, signer: Signer, token: str, *, allowed_modes: Iterable[str],
                      consume: bool = False) -> dict:
    """Verify a launch token and return its server-side payload.

    :param store: the store used by :func:`issue_launch_token`.
    :param signer: the signer used by :func:`issue_launch_token`.
    :param token: the token.
    :param allowed_modes: modes this route accepts; any other mode is rejected.
    :param consume: True = single use: the payload is deleted once read (a second read fails). The token is
        validated first (signature, session, mode) and claimed last with ``store.claim``, so only one of
        several concurrent requests gets the payload, and a rejected request (e.g. wrong mode) does not burn
        the token. A store without ``claim`` falls back to read-then-delete with a
        :class:`NonAtomicConsumeWarning`.
    :return: the payload dict (includes ``mode``).
    :raises LaunchTokenInvalid: bad signature, store session missing or expired, wrong mode, or (consume)
        already used by a concurrent request.
    """
    try:
        data: Any = signer.loads(token)
    except Exception as exc:
        raise LaunchTokenInvalid(str(exc) or "Launch token is invalid.") from exc
    session_id = data.get("session_id", "") if isinstance(data, dict) else ""
    if not session_id or not isinstance(session_id, str):
        raise LaunchTokenInvalid("Launch session id is invalid.")
    payload = store.get(session_id)
    if not payload:
        raise LaunchTokenInvalid("Launch session expired or does not exist.")
    if payload.get("mode") not in set(allowed_modes):
        raise LaunchTokenInvalid("Launch token mode is not valid for this view.")
    if consume:
        claim = getattr(store, "claim", None)
        if claim is None:
            warnings.warn(
                f"{type(store).__name__} has no claim(session_id, ttl): consume=True is not atomic, so "
                "concurrent requests with the same launch token can all succeed.",
                NonAtomicConsumeWarning,
                stacklevel=2,
            )
        elif not claim(session_id, _claim_ttl(data)):
            raise LaunchTokenInvalid("Launch token was already used.")
        store.delete(session_id)
    return payload
