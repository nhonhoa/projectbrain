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


@override_settings(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=False)
def test_w002_lax():
    assert ids(checks.check_cookie_settings(None)) == ["hub_embed.W002"]


@override_settings(SESSION_COOKIE_SAMESITE="None", SESSION_COOKIE_SECURE=True)
def test_w002_ok():
    assert checks.check_cookie_settings(None) == []
