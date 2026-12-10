import pytest

from hub_features.releases.testing import (
    assert_all_urls_classified,
    dev_mode_on_login,  # noqa: F401
    unclassified_url_names,
)

pytestmark = pytest.mark.django_db


def test_all_urls_classified_in_test_urlconf():
    assert unclassified_url_names() == []
    assert_all_urls_classified()


def test_unclassified_url_detected():
    assert unclassified_url_names("tests.urls_extra") == ["unlisted_page"]
    with pytest.raises(AssertionError, match="unlisted_page"):
        assert_all_urls_classified("tests.urls_extra")


def test_dev_mode_on_login_fixture(client, user, dev_mode_on_login):  # noqa: F811
    client.force_login(user)
    assert client.get("/dev/").status_code == 200
