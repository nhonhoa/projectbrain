import pytest

pytest.importorskip("django")

from django.contrib.auth import get_user_model
from django.test import override_settings

from hub_embed.contrib import your_sso_sdk as adapter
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


def test_real_token_without_sdk_is_unavailable():
    try:
        import your_sso_sdk  # noqa: F401
    except ImportError:
        with pytest.raises(SsoIdentityError) as info:
            adapter.verify_and_provision("abc.def.ghi")
        assert info.value.error_code == "sso_unavailable"
    else:
        pytest.skip("your_sso_sdk installed")
