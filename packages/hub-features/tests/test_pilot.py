import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from hub_features.releases import services as svc
from hub_features.releases.models import FeatureReleaseLog, FeatureUsageLog

pytestmark = pytest.mark.django_db


def test_pilot_visible_only_in_pilot_scope_or_dev_mode(scoped, admin):
    svc.set_status("trial", "pilot", ["a"], "try in a", admin)
    assert svc.is_visible(admin, "a", "trial", False)
    assert not svc.is_visible(admin, "b", "trial", False)
    assert svc.is_visible(admin, "b", "trial", True)
    assert not svc.is_visible(admin, None, "trial", False)


def test_pilot_http_follows_current_scope(scoped, user_client, admin):
    svc.set_status("trial", "pilot", ["b"], "try in b", admin)
    assert user_client.get(reverse("pilot_page"), HTTP_X_SCOPE="a").status_code == 404
    assert user_client.get(reverse("pilot_page"), HTTP_X_SCOPE="b").status_code == 200
    assert user_client.get(reverse("pilot_page")).status_code == 404  # no scope selected


def test_without_scope_setting_pilot_is_dev_mode_only(user_client, admin):
    svc.set_status("trial", "pilot", [], "no scope configured", admin)
    assert svc.scope_choices() == []
    assert user_client.get(reverse("pilot_page"), HTTP_X_SCOPE="a").status_code == 404
    user_client.get("/pilot/?mode=dev")
    assert user_client.get(reverse("pilot_page")).status_code == 200


def test_pilot_requires_scope_only_when_scope_configured(scoped, admin):
    with pytest.raises(ValidationError):
        svc.set_status("trial", "pilot", [], "missing scope", admin)
    with pytest.raises(ValidationError):
        svc.set_status("trial", "pilot", ["zzz"], "unknown scope", admin)


def test_scope_cleared_when_not_pilot(scoped, admin):
    svc.set_status("trial", "pilot", ["a"], "x", admin)
    svc.set_status("trial", "public", ["a"], "y", admin)
    assert FeatureReleaseLog.objects.first().pilot_scopes == []
    assert svc.feature_status("trial") == "public"


def test_usage_records_scope(scoped, user_client, admin):
    svc.set_status("trial", "pilot", ["a"], "x", admin)
    user_client.get(reverse("pilot_page"), HTTP_X_SCOPE="a")
    assert FeatureUsageLog.objects.get().scope_key == "a"
