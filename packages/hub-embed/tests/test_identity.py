import pytest

pytest.importorskip("django")

from django.contrib.auth import get_user_model
from django.core.cache import cache

from hub_embed.errors import (
    SSO_REQUIRED,
    SSO_TOKEN_DENIED,
    SSO_TOKEN_INVALID,
    TOKEN_IN_QUERY,
    EmbedLaunchError,
)
from hub_embed.identity import SSO_TOKEN_FIELD, read_sso_token, resolve_embed_user
from tests import fakes

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _reset():
    cache.clear()
    fakes.CALLS.clear()


@pytest.fixture
def alice():
    return get_user_model().objects.create_user("alice", password="x")


def test_read_sso_token_rejects_query_string():
    with pytest.raises(EmbedLaunchError) as info:
        read_sso_token({}, {SSO_TOKEN_FIELD: "t"})
    assert info.value.status_code == 400 and info.value.error_code == TOKEN_IN_QUERY


def test_read_sso_token_from_body():
    assert read_sso_token({SSO_TOKEN_FIELD: " abc "}, {}) == "abc"
    assert read_sso_token({}, None) == ""


def test_missing_token_required():
    with pytest.raises(EmbedLaunchError) as info:
        resolve_embed_user({}, {})
    assert info.value.status_code == 403 and info.value.error_code == SSO_REQUIRED
    assert info.value.as_response_data() == {"error": str(info.value), "error_code": SSO_REQUIRED}


def test_missing_token_optional():
    assert resolve_embed_user({}, {}, require_sso=False) is None


def test_cache_hit_skips_verifier(alice):
    data = {SSO_TOKEN_FIELD: "user:alice"}
    assert resolve_embed_user(data, {}) == alice
    assert resolve_embed_user(data, {}) == alice
    assert len(fakes.CALLS) == 1


def test_cached_inactive_user_rejected(alice):
    data = {SSO_TOKEN_FIELD: "user:alice"}
    resolve_embed_user(data, {})
    alice.is_active = False
    alice.save()
    with pytest.raises(EmbedLaunchError) as info:
        resolve_embed_user(data, {})
    assert info.value.error_code == SSO_TOKEN_DENIED


def test_inactive_user_from_verifier_rejected():
    get_user_model().objects.create_user("bob", is_active=False)
    with pytest.raises(EmbedLaunchError) as info:
        resolve_embed_user({SSO_TOKEN_FIELD: "user:bob"}, {})
    assert info.value.status_code == 403


def test_verifier_error_is_mapped():
    with pytest.raises(EmbedLaunchError) as info:
        resolve_embed_user({SSO_TOKEN_FIELD: "nope"}, {})
    assert (info.value.status_code, info.value.error_code) == (401, SSO_TOKEN_INVALID)


def test_external_user_id_part_of_cache_key(alice):
    resolve_embed_user({SSO_TOKEN_FIELD: "user:alice", "external_user_id": "a"}, {})
    resolve_embed_user({SSO_TOKEN_FIELD: "user:alice", "external_user_id": "b"}, {})
    assert len(fakes.CALLS) == 2
