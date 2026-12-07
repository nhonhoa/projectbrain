"""Framework-free core: launch tokens over a pluggable store, caller SSO verification, page helpers."""

import subprocess
import sys
import threading
import warnings
from dataclasses import dataclass, field

import pytest

from hub_embed.core import (
    HmacSigner,
    LaunchTokenInvalid,
    MemoryLaunchStore,
    MemoryTTLCache,
    NonAtomicConsumeWarning,
    VerifiedClaims,
    frame_headers,
    issue_launch_token,
    read_launch_token,
    read_sso_token,
    render_error_page,
    static_dir,
    verify_caller_claims,
)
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

SECRET = "x" * 32


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_core_imports_without_django():
    code = (
        "import sys; sys.modules['django'] = None; sys.modules['fastapi'] = None\n"
        "import hub_embed.core, hub_embed.errors\n"
        "assert 'django' not in [m for m in sys.modules if sys.modules[m] is not None]\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


# ---------------------------------------------------------------- tokens


def test_issue_and_read_roundtrip():
    store, signer = MemoryLaunchStore(), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {"user_id": 7, "mode": "x"}, mode="report", ttl=60)
    assert "/" not in token and "user_id" not in token
    payload = read_launch_token(store, signer, token, allowed_modes=["report"])
    assert payload == {"user_id": 7, "mode": "report"}
    # not consumed by default
    assert read_launch_token(store, signer, token, allowed_modes=("report",))["user_id"] == 7


def test_consume_is_single_use_but_wrong_mode_does_not_consume():
    store, signer = MemoryLaunchStore(), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {"a": 1}, mode="m")
    with pytest.raises(LaunchTokenInvalid, match="mode"):
        read_launch_token(store, signer, token, allowed_modes=["other"], consume=True)
    assert read_launch_token(store, signer, token, allowed_modes=["m"], consume=True)["a"] == 1
    with pytest.raises(LaunchTokenInvalid, match="expired"):
        read_launch_token(store, signer, token, allowed_modes=["m"], consume=True)


def test_store_expiry():
    clock = Clock()
    store, signer = MemoryLaunchStore(clock=clock), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {}, mode="m", ttl=10)
    clock.now += 11
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(store, signer, token, allowed_modes=["m"])


@pytest.mark.parametrize("bad", ["", "abc", "abc.def", "garbage.with.dots"])
def test_bad_tokens(bad):
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(MemoryLaunchStore(), HmacSigner(SECRET), bad, allowed_modes=["m"])


def test_tampered_or_other_key_or_salt_rejected():
    store = MemoryLaunchStore()
    token = issue_launch_token(store, HmacSigner(SECRET), {}, mode="m")
    for signer in (HmacSigner("y" * 32), HmacSigner(SECRET, salt="other")):
        with pytest.raises(LaunchTokenInvalid):
            read_launch_token(store, signer, token, allowed_modes=["m"])
    body, mac = token.split(".")
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(store, HmacSigner(SECRET), body[:-2] + "AA." + mac, allowed_modes=["m"])


def test_signer_max_age_and_short_key():
    clock = Clock()
    signer = HmacSigner(SECRET, max_age=5, clock=clock)
    token = signer.dumps({"k": 1})
    assert signer.loads(token) == {"k": 1}
    clock.now += 6
    with pytest.raises(LaunchTokenInvalid):
        signer.loads(token)
    with pytest.raises(ValueError):
        HmacSigner("short")


def race_consume(store, signer, token, *, allowed_modes=("m",)):
    """Two threads consume the same token; both ``get`` calls finish before either goes on (barrier), which
    is the interleaving of two concurrent requests. Returns (successes, failures)."""
    barrier = threading.Barrier(2, timeout=5)
    real_get = store.get

    def get_then_wait(session_id):
        payload = real_get(session_id)
        barrier.wait()
        return payload

    store.get = get_then_wait
    ok, failed = [], []

    def worker():
        try:
            ok.append(read_launch_token(store, signer, token, allowed_modes=allowed_modes, consume=True))
        except LaunchTokenInvalid as exc:
            failed.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    return ok, failed


def test_consume_race_only_one_request_wins():
    store, signer = MemoryLaunchStore(), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {"a": 1}, mode="m")
    ok, failed = race_consume(store, signer, token)
    assert len(ok) == 1 and len(failed) == 1, (ok, failed)
    assert "already used" in str(failed[0])


def test_claim_marker_outlives_token_and_wrong_mode_does_not_claim():
    clock = Clock()
    store, signer = MemoryLaunchStore(clock=clock), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {}, mode="m", ttl=30)
    with pytest.raises(LaunchTokenInvalid, match="mode"):
        read_launch_token(store, signer, token, allowed_modes=["other"], consume=True)
    assert store._claims == {}
    read_launch_token(store, signer, token, allowed_modes=["m"], consume=True)
    (expires,) = store._claims.values()
    assert expires >= clock.now + 30
    assert store.claim("other-id", 5) and not store.claim("other-id", 5)
    clock.now += 6
    assert store.claim("other-id", 5)  # an expired marker no longer blocks (and is pruned)


def test_custom_store_protocol():
    class DictStore:
        def __init__(self):
            self.data, self.ttls = {}, {}

        def set(self, sid, payload, ttl):
            self.data[sid], self.ttls[sid] = payload, ttl

        def get(self, sid):
            return self.data.get(sid)

        def delete(self, sid):
            self.data.pop(sid, None)

    store, signer = DictStore(), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {"shop": "S1"}, mode="m", ttl=120)
    assert list(store.ttls.values()) == [120]
    assert read_launch_token(store, signer, token, allowed_modes=["m"]) == {"shop": "S1", "mode": "m"}
    # a store written before claim() still works, but single use is not race-free: say so, loudly
    with pytest.warns(NonAtomicConsumeWarning, match="claim"):
        assert read_launch_token(store, signer, token, allowed_modes=["m"], consume=True)["shop"] == "S1"
    assert store.data == {}


def test_custom_store_with_claim_is_used():
    class ClaimStore(MemoryLaunchStore):
        def __init__(self):
            super().__init__()
            self.claimed = []

        def claim(self, sid, ttl):
            self.claimed.append(ttl)
            return super().claim(sid, ttl)

    store, signer = ClaimStore(), HmacSigner(SECRET)
    token = issue_launch_token(store, signer, {}, mode="m", ttl=120)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        read_launch_token(store, signer, token, allowed_modes=["m"], consume=True)
    assert store.claimed and store.claimed[0] >= 120


# ---------------------------------------------------------------- read_sso_token


def test_read_sso_token():
    assert read_sso_token({"sso_access_token": "  t  "}, {}) == "t"
    assert read_sso_token({}, None) == "" and read_sso_token(None, None) == ""
    with pytest.raises(EmbedLaunchError) as info:
        read_sso_token({}, {"sso_access_token": "t"})
    assert (info.value.status_code, info.value.error_code) == (400, TOKEN_IN_QUERY)


# ---------------------------------------------------------------- verify_caller_claims


class FakeUserTokenError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class FakeVerified:
    sub: str
    client_id: str
    claims: dict = field(default_factory=dict)
    userinfo: dict = field(default_factory=dict)
    expires_at: float | None = None


class FakeVerifier:
    """Mirrors UserTokenVerifier: token 'jwt:<azp>:<sub>:<codes>' or 'idp-down' / 'boom'."""

    def __init__(self, *client_ids):
        self.clients = {cid: object() for cid in client_ids}
        self.calls = []

    def verify(self, token, *, require_client_code=None):
        self.calls.append((token, require_client_code))
        if token == "idp-down":
            raise FakeUserTokenError("idp_unavailable")
        if token == "boom":
            raise RuntimeError("unexpected")
        parts = token.split(":")
        if len(parts) != 4 or parts[0] != "jwt":
            raise FakeUserTokenError("token_invalid")
        _, azp, sub, codes = parts
        if azp == "expired":
            raise FakeUserTokenError("token_expired")
        if azp == "lying":  # a broken verifier that lets another client's token through
            return FakeVerified(sub, "cid-other", {"sub": sub, "azp": "cid-other"})
        if azp not in self.clients:
            raise FakeUserTokenError("wrong_client")
        allowed = [c for c in codes.split(",") if c]
        if require_client_code and require_client_code not in allowed:
            raise FakeUserTokenError("no_client_permission")
        return FakeVerified(
            sub, azp, {"sub": sub, "azp": azp, "exp": 9999999999},
            {"sub": sub, "preferred_username": f"u-{sub}", "allowed_client_codes": allowed},
        )


def verify(token, verifier=None, caller="shop", **kw):
    kw.setdefault("cache", MemoryTTLCache())
    verifier = verifier or FakeVerifier("cid-shop")
    return verify_caller_claims(token, caller_client_code=caller, verifier=verifier, **kw)


def error_of(token, **kw):
    with pytest.raises(EmbedLaunchError) as info:
        verify(token, **kw)
    return info.value.status_code, info.value.error_code


def test_verify_happy_path():
    verifier = FakeVerifier("cid-shop")
    result = verify("jwt:cid-shop:s1:shop", verifier)
    assert isinstance(result, VerifiedClaims)
    assert (result.sub, result.subject, result.username, result.azp) == ("s1", "s1", "u-s1", "cid-shop")
    assert result.client_code == "shop" and result.claims["allowed_client_codes"] == ["shop"]
    assert verifier.calls == [("jwt:cid-shop:s1:shop", "shop")]


@pytest.mark.parametrize(
    "token,kw,expected",
    [
        ("jwt:cid-shop:s1:shop", {"caller": " "}, (403, SSO_CALLER_UNKNOWN)),
        ("", {}, (403, SSO_REQUIRED)),
        ("jwt:cid-other:s1:shop", {}, (403, SSO_WRONG_CLIENT)),
        ("jwt:cid-shop:s1:other", {}, (403, SSO_TOKEN_DENIED)),
        ("jwt:expired:s1:shop", {}, (401, SSO_TOKEN_INVALID)),
        ("garbage", {}, (401, SSO_TOKEN_INVALID)),
        ("idp-down", {}, (503, SSO_IDP_UNAVAILABLE)),
        ("boom", {}, (401, SSO_UNAVAILABLE)),
        ("jwt:lying:s1:shop", {}, (403, SSO_WRONG_CLIENT)),
        ("jwt:cid-shop::shop", {}, (401, SSO_TOKEN_INVALID)),
    ],
)
def test_verify_errors(token, kw, expected):
    assert error_of(token, **kw) == expected


def test_ambiguous_verifier_fails_closed_unless_client_id_given():
    verifier = FakeVerifier("cid-shop", "cid-other")
    assert error_of("jwt:cid-shop:s1:shop", verifier=verifier) == (401, SSO_UNAVAILABLE)
    assert verify("jwt:cid-shop:s1:shop", verifier, caller_client_id="cid-shop").sub == "s1"
    # the other trusted client is still refused for this caller
    assert error_of("jwt:cid-other:s1:shop", verifier=verifier, caller_client_id="cid-shop") == (
        403, SSO_WRONG_CLIENT,
    )


def test_cache_hits_and_is_keyed_by_caller():
    verifier, cache = FakeVerifier("cid-shop"), MemoryTTLCache()
    verify("jwt:cid-shop:s1:shop,b2b", verifier, cache=cache)
    verify("jwt:cid-shop:s1:shop,b2b", verifier, cache=cache)
    assert len(verifier.calls) == 1
    verify("jwt:cid-shop:s1:shop,b2b", verifier, caller="b2b", cache=cache)
    assert len(verifier.calls) == 2
    verify("jwt:cid-shop:s1:shop,b2b", verifier, cache=None)
    assert len(verifier.calls) == 3


def test_errors_not_cached():
    verifier, cache = FakeVerifier("cid-shop"), MemoryTTLCache()
    for _ in range(2):
        error_of("idp-down", verifier=verifier, cache=cache)
    assert len(verifier.calls) == 2


def test_test_tokens_only_when_allowed():
    assert error_of("test-sso:s9") == (401, SSO_TOKEN_INVALID)
    result = verify("test-sso:s9", allow_test_tokens=True)
    assert result.sub == "s9" and result.claims["allowed_client_codes"] == ["shop"]
    assert error_of("test-sso: ", allow_test_tokens=True) == (403, SSO_TOKEN_DENIED)


def test_memory_ttl_cache_expiry_and_bound():
    clock = Clock()
    cache = MemoryTTLCache(max_size=2, clock=clock)
    cache.set("a", 1, 10)
    clock.now += 11
    assert cache.get("a") is None
    for key in "bcd":
        cache.set(key, key, 10)
    assert cache.get("b") is None and cache.get("d") == "d"


# ---------------------------------------------------------------- page helpers


def test_frame_headers():
    headers = frame_headers(["https://a.example", "https://b.example:8443/", "https://a.example"])
    assert headers == {
        "Content-Security-Policy": "frame-ancestors https://a.example https://b.example:8443",
        "Referrer-Policy": "same-origin",
    }
    assert frame_headers("https://a.example 'self'")["Content-Security-Policy"].endswith("'self'")
    assert frame_headers([])["Content-Security-Policy"] == "frame-ancestors 'none'"
    for bad in ("https://a.example; script-src *", "javascript:x", "https://a.example/path"):
        with pytest.raises(ValueError):
            frame_headers([bad])


def test_error_page():
    page = render_error_page(404, "<b>x</b>", error_code="sso_token_invalid")
    assert "Phiên làm việc đã hết hạn" in page and "&lt;b&gt;x&lt;/b&gt;" in page
    assert '<button type="button" id="hub-embed-refresh" data-hub-embed-refresh>' in page
    assert "HubEmbedFrame.init()" in page
    assert '"error_code": "sso_token_invalid"' in page
    assert "Không có quyền truy cập" in render_error_page(403)
    assert 'id="hub-embed-refresh"' not in render_error_page(500, refresh=False)


def test_static_dir():
    assert {p.name for p in static_dir().iterdir()} >= {"embed-frame.js", "embed-host.js"}
