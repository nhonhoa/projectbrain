import pytest

pytest.importorskip("django")

from django.contrib.auth import get_user_model
from django.test import override_settings

from hub_embed.contrib import oidc_sdk as adapter
from hub_embed.errors import SSO_TOKEN_DENIED, SSO_TOKEN_INVALID, SsoIdentityError

pytestmark = pytest.mark.django_db


def test_test_token_disabled_by_default():
    with pytest.raises(SsoIdentityError) as info:
        adapter.verify_and_provision("test-sso:alice")
    assert info.value.error_code == SSO_TOKEN_INVALID


@override_settings(HUB_EMBED_SSO_TEST_TOKENS_ALLOWED=True)
def test_test_token_enabled():
    user = get_user_model().objects.create_user("alice")
    assert adapter.verify_and_provision("test-sso:alice") == user
    with pytest.raises(SsoIdentityError) as info:
        adapter.verify_and_provision("test-sso:ghost")
    assert info.value.error_code == SSO_TOKEN_DENIED


def test_real_token_without_sdk_setting_is_unavailable(caplog):
    with caplog.at_level("ERROR"), pytest.raises(SsoIdentityError) as info:
        adapter.verify_and_provision("abc.def.ghi")
    assert info.value.error_code == "sso_unavailable"
    assert "HUB_EMBED_SSO_SDK_TOKENS" in caplog.text and "HUB_EMBED_SSO_SDK_TOKENS" not in str(info.value)


@override_settings(HUB_EMBED_SSO_SDK_TOKENS="no_such_sso_sdk.user_token")
def test_real_token_with_missing_sdk_is_unavailable():
    with pytest.raises(SsoIdentityError) as info:
        adapter.verify_and_provision("abc.def.ghi")
    assert info.value.error_code == "sso_unavailable"
