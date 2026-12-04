import pytest

pytest.importorskip("django")

import sys
import types

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings

from hub_embed.contrib import your_sso_sdk as adapter
from hub_embed.identity import resolve_embed_identity, resolve_embed_user

pytestmark = pytest.mark.django_db
CALLS = []


def claims_verifier(access_token, *, external_user_id=""):
    CALLS.append(access_token)
    user = get_user_model().objects.get(username="alice")
    user.sso_claims = {"data_scope": ["A1"]}
    return user


@pytest.fixture(autouse=True)
def _clean():
    cache.clear()
    CALLS.clear()


@override_settings(HUB_EMBED_SSO_VERIFIER=f"{__name__}.claims_verifier")
def test_claims_survive_the_identity_cache():
    user = get_user_model().objects.create_user("alice")
    data = {"sso_access_token": "t"}
    for _ in range(2):
        identity = resolve_embed_identity(data, {})
        assert identity.user == user
        assert identity.claims == {"data_scope": ["A1"]}
    assert CALLS == ["t"]
    assert resolve_embed_user(data, {}) == user


def test_no_token_optional_gives_none():
    assert resolve_embed_identity({}, {}, require_sso=False) is None


def test_adapter_attaches_userinfo_claims(monkeypatch):
    user = get_user_model().objects.create_user("bob")
    verified = types.SimpleNamespace(userinfo={"sub": "s1"})
    monkeypatch.setattr(adapter, "_verify_with_sdk", lambda token: verified)
    monkeypatch.setattr(adapter, "_provision_with_sdk", lambda token, v: user)
    assert adapter.verify_and_provision("a.b.c").sso_claims == {"sub": "s1"}


def test_old_sdk_names_required_version_in_log_only(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "your_sso_sdk.user_token", None)
    with caplog.at_level("ERROR"), pytest.raises(adapter.SsoIdentityError) as info:
        adapter.verify_and_provision("a.b.c")
    assert "0.7.0" not in str(info.value)  # the client gets a generic message
    assert "0.7.0" in caplog.text
