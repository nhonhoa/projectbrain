"""verify_caller_token: verify-only path bound to the calling client (no User provisioning)."""

import pytest

pytest.importorskip("django")

import sys
import types
from dataclasses import dataclass, field

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings

from hub_embed.contrib import oidc_sdk as adapter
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
from hub_embed.identity import VerifiedClaims, verify_caller_token

pytestmark = pytest.mark.django_db

CALLERS = {"portal-app": "cid-portal", "shop-client": {"client_id": "cid-shop", "slug": "shop"}}
SDK_CALLS = []


@dataclass(frozen=True)
class FakeTrustedClient:
    client_id: str
    slug: str | None = None
    client_secret: str = ""
    require_signed: bool = False


class FakeUserTokenError(Exception):
    def __init__(self, code, message=""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class FakeVerified:
    sub: str
    client_id: str
    slug: str
    method: str = "signature"
    claims: dict = field(default_factory=dict)
    userinfo: dict = field(default_factory=dict)


def fake_verify_user_token(token, *, allowed_clients=None, expected_sub=None, require_client_code=None,
                           userinfo=True):
    """Fake SDK: token 'jwt:<azp>:<sub>:<code,code>' or 'idp-down'. Mirrors the SDK's checks."""
    SDK_CALLS.append((token, tuple(allowed_clients or ()), require_client_code))
    if token == "idp-down":
        raise FakeUserTokenError("idp_unavailable")
    parts = token.split(":")
    if len(parts) != 4 or parts[0] != "jwt":
        raise FakeUserTokenError("token_invalid")
    _, azp, sub, codes = parts
    client = {c.client_id: c for c in allowed_clients or ()}.get(azp)
    if client is None:
        raise FakeUserTokenError("wrong_client")
    allowed_codes = [c for c in codes.split(",") if c]
    if require_client_code and require_client_code not in allowed_codes:
        raise FakeUserTokenError("no_client_permission")
    return FakeVerified(
        sub=sub, client_id=azp, slug=client.slug or "derived",
        claims={"sub": sub, "azp": azp, "exp": 9999999999},
        userinfo={"sub": sub, "allowed_client_codes": allowed_codes, "data_scope": ["A1"]},
    )


@pytest.fixture
def fake_sdk(monkeypatch):
    pkg = types.ModuleType("fake_sso_sdk")
    mod = types.ModuleType("fake_sso_sdk.user_token")
    mod.TrustedClient = FakeTrustedClient
    mod.UserTokenError = FakeUserTokenError
    mod.verify_user_token = fake_verify_user_token
    mod.trusted_clients = lambda include_self=True: [FakeTrustedClient("cid-portal", "portal")]
    pkg.user_token = mod
    monkeypatch.setitem(sys.modules, "fake_sso_sdk", pkg)
    monkeypatch.setitem(sys.modules, "fake_sso_sdk.user_token", mod)
    return mod


@pytest.fixture(autouse=True)
def _clean(settings):
    settings.HUB_EMBED_SSO_CLAIMS_VERIFIER = "hub_embed.contrib.oidc_sdk.verify_caller_claims"
    settings.HUB_EMBED_SSO_SDK_TOKENS = "fake_sso_sdk.user_token"
    settings.HUB_EMBED_SSO_CALLER_CLIENTS = CALLERS
    cache.clear()
    SDK_CALLS.clear()


def body(token):
    return {"sso_access_token": token}


def error_of(data, query=None, caller="portal-app"):
    with pytest.raises(EmbedLaunchError) as info:
        verify_caller_token(data, query or {}, caller_client_code=caller)
    return info.value


def test_happy_path_returns_claims_and_creates_no_user(fake_sdk):
    result = verify_caller_token(body("jwt:cid-portal:s1:portal-app"), {}, caller_client_code="portal-app")
    assert isinstance(result, VerifiedClaims)
    assert result.subject == "s1" and result.client_code == "portal-app"
    assert result.claims["data_scope"] == ["A1"] and result.claims["azp"] == "cid-portal"
    assert get_user_model().objects.count() == 0
    # the SDK got the caller's client as the ONLY trusted client, slug taken from the SDK's trusted list
    _, allowed, required = SDK_CALLS[0]
    assert allowed == (FakeTrustedClient("cid-portal", "portal"),) and required == "portal-app"


def test_slug_from_setting(fake_sdk):
    verify_caller_token(body("jwt:cid-shop:s1:shop-client"), {}, caller_client_code="shop-client")
    assert SDK_CALLS[0][1] == (FakeTrustedClient("cid-shop", "shop"),)


@pytest.mark.parametrize("caller", ["", "   ", None])
def test_caller_client_code_required(fake_sdk, caller):
    exc = error_of(body("jwt:cid-portal:s1:portal-app"), caller=caller)
    assert (exc.status_code, exc.error_code) == (403, SSO_CALLER_UNKNOWN)
    assert SDK_CALLS == []


def test_unconfigured_caller_rejected(fake_sdk):
    exc = error_of(body("jwt:cid-other:s1:other-app"), caller="other-app")
    assert (exc.status_code, exc.error_code) == (403, SSO_CALLER_UNKNOWN)


def test_token_issued_to_another_client_rejected(fake_sdk):
    # a token of shop-client's OIDC client, presented by portal-app (user even has both codes)
    exc = error_of(body("jwt:cid-shop:s1:portal-app,shop-client"), caller="portal-app")
    assert (exc.status_code, exc.error_code) == (403, SSO_WRONG_CLIENT)


def test_sdk_result_bound_to_other_client_rejected(fake_sdk, monkeypatch):
    # defense in depth: even if the SDK returned a result for another client, it is refused
    def lying_sdk(token, **kwargs):
        claims = {"sub": "s1", "azp": "cid-shop"}
        return FakeVerified(sub="s1", client_id="cid-shop", slug="shop", claims=claims)

    monkeypatch.setattr(fake_sdk, "verify_user_token", lying_sdk)
    exc = error_of(body("jwt:cid-shop:s1:portal-app"))
    assert exc.error_code == SSO_WRONG_CLIENT


def test_user_without_access_to_caller_client_rejected(fake_sdk):
    exc = error_of(body("jwt:cid-portal:s1:shop-client"))
    assert (exc.status_code, exc.error_code) == (403, SSO_TOKEN_DENIED)


def test_token_in_query_string_rejected(fake_sdk):
    exc = error_of({}, query={"sso_access_token": "jwt:cid-portal:s1:portal-app"})
    assert (exc.status_code, exc.error_code) == (400, TOKEN_IN_QUERY)
    assert SDK_CALLS == []


def test_missing_token(fake_sdk):
    exc = error_of({})
    assert (exc.status_code, exc.error_code) == (403, SSO_REQUIRED)


def test_invalid_token_and_idp_down(fake_sdk):
    assert error_of(body("garbage")).error_code == SSO_TOKEN_INVALID
    exc = error_of(body("idp-down"))
    assert (exc.status_code, exc.error_code) == (503, SSO_IDP_UNAVAILABLE)


def test_cache_keyed_by_token_and_caller(fake_sdk):
    token = "jwt:cid-portal:s1:portal-app,shop-client"
    for _ in range(2):
        assert verify_caller_token(body(token), {}, caller_client_code="portal-app").subject == "s1"
    assert len(SDK_CALLS) == 1
    # same token, other caller: not a cache hit, re-verified and refused (token not issued to shop-client)
    exc = error_of(body(token), caller="shop-client")
    assert exc.error_code == SSO_WRONG_CLIENT
    assert len(SDK_CALLS) == 2


def test_errors_are_not_cached(fake_sdk):
    for _ in range(2):
        error_of(body("jwt:cid-portal:s1:shop-client"))
    assert len(SDK_CALLS) == 2


def test_sdk_missing_fails_closed(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "fake_sso_sdk.user_token", None)  # missing
    with caplog.at_level("ERROR"):
        exc = error_of(body("jwt:cid-portal:s1:portal-app"))
    assert (exc.status_code, exc.error_code) == (401, SSO_UNAVAILABLE)
    assert "fake_sso_sdk" not in str(exc) and "fake_sso_sdk.user_token" in caplog.text


@override_settings(SSO_ENABLED=False)
def test_sso_disabled_fails_closed(fake_sdk):
    assert error_of(body("jwt:cid-portal:s1:portal-app")).error_code == SSO_UNAVAILABLE


def test_unexpected_verifier_error_fails_closed(fake_sdk, monkeypatch):
    def broken(token, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(fake_sdk, "verify_user_token", broken)
    exc = error_of(body("jwt:cid-portal:s1:portal-app"))
    assert (exc.status_code, exc.error_code) == (401, SSO_UNAVAILABLE)


def caller_claims_verifier(access_token, *, caller_client_code):
    return {"sub": "u1", "data_scope": [caller_client_code]}


def no_sub_verifier(access_token, *, caller_client_code):
    return {"data_scope": ["A1"]}


def test_pluggable_claims_verifier(settings):
    settings.HUB_EMBED_SSO_CLAIMS_VERIFIER = f"{__name__}.caller_claims_verifier"
    result = verify_caller_token(body("any"), None, caller_client_code="shop-client")
    assert result == VerifiedClaims({"sub": "u1", "data_scope": ["shop-client"]}, "shop-client", "u1")


def test_claims_without_sub_rejected(settings):
    settings.HUB_EMBED_SSO_CLAIMS_VERIFIER = f"{__name__}.no_sub_verifier"
    assert error_of(body("any")).error_code == SSO_TOKEN_INVALID


def test_test_tokens(settings):
    assert error_of(body("test-sso:u1")).error_code == SSO_TOKEN_INVALID
    settings.HUB_EMBED_SSO_TEST_TOKENS_ALLOWED = True
    assert verify_caller_token(body("test-sso:u1"), {}, caller_client_code="portal-app").subject == "u1"
    assert get_user_model().objects.count() == 0


def test_old_adapter_mapping_unchanged():
    assert adapter.SDK_ERROR_MAP["wrong_client"] == (403, SSO_TOKEN_DENIED)
