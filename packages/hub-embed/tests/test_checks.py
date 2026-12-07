import pytest

pytest.importorskip("django")

from django.test import override_settings

from hub_embed import checks

LOCMEM = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REDIS = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": "redis://x"}}


def ids(result):
    return [item.id for item in result]


@override_settings(DEBUG=False, CACHES=LOCMEM)
def test_w001_locmem_without_debug():
    assert ids(checks.check_cache_backend(None)) == ["hub_embed.W001"]


@override_settings(DEBUG=True, CACHES=LOCMEM)
def test_w001_silent_in_debug():
    assert checks.check_cache_backend(None) == []


@override_settings(DEBUG=False, CACHES=REDIS)
def test_w001_silent_with_shared_cache():
    assert checks.check_cache_backend(None) == []


@override_settings(CACHES={"default": {"BACKEND": checks.FILEBASED_BACKEND, "LOCATION": "/tmp/x"}})
def test_w004_filebased_cache_claim_not_atomic():
    assert ids(checks.check_cache_claim_atomic(None)) == ["hub_embed.W004"]


@override_settings(CACHES=REDIS)
def test_w004_silent_with_atomic_cache():
    assert checks.check_cache_claim_atomic(None) == []


@override_settings(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=False)
def test_w002_lax():
    assert ids(checks.check_cookie_settings(None)) == ["hub_embed.W002"]


@override_settings(SESSION_COOKIE_SAMESITE="None", SESSION_COOKIE_SECURE=True)
def test_w002_ok():
    assert checks.check_cookie_settings(None) == []


@override_settings(
    HUB_EMBED_SSO_VERIFIER="hub_embed.contrib.oidc_sdk.verify_and_provision", HUB_EMBED_SSO_SDK_TOKENS=""
)
def test_w003_contrib_verifier_without_sdk():
    assert ids(checks.check_sso_sdk(None)) == ["hub_embed.W003"]


@override_settings(
    HUB_EMBED_SSO_VERIFIER="hub_embed.contrib.oidc_sdk.verify_and_provision",
    HUB_EMBED_SSO_SDK_TOKENS="some_sdk.user_token",
)
def test_w003_silent_when_sdk_named():
    assert checks.check_sso_sdk(None) == []


@override_settings(
    HUB_EMBED_SSO_VERIFIER="tests.fakes.fake_verifier",
    HUB_EMBED_SSO_CLAIMS_VERIFIER="tests.fakes.fake_verifier",
)
def test_w003_silent_with_own_verifiers():
    assert checks.check_sso_sdk(None) == []
