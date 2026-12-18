import pytest
from django.core.exceptions import ValidationError

from hub_features.releases import services as svc
from hub_features.releases.models import FeatureReleaseLog, FeatureUsageLog

pytestmark = pytest.mark.django_db


def test_feature_for_url():
    assert svc.feature_for_url("dev_page") == "labs"
    assert svc.feature_for_url("core_page") is None
    assert svc.feature_for_url(None) is None


def test_set_status_requires_note_and_logs(admin):
    with pytest.raises(ValidationError):
        svc.set_status("labs", "public", [], "  ", admin)
    assert svc.feature_status("labs") == "dev"
    svc.set_status("labs", "public", [], "stable", admin)
    log = FeatureReleaseLog.objects.get()
    assert (log.old_status, log.new_status, log.note, log.changed_by) == ("dev", "public", "stable", admin)


def test_set_status_rejects_unknown_key_and_status(admin):
    with pytest.raises(ValidationError):
        svc.set_status("nope", "public", [], "x", admin)
    with pytest.raises(ValidationError):
        svc.set_status("labs", "beta", [], "x", admin)


def test_state_cache_is_shared_within_a_request(admin, django_assert_num_queries):
    svc.set_status("labs", "public", [], "x", admin)
    cache = {}
    with django_assert_num_queries(1):
        for _ in range(5):
            svc.feature_status("labs", cache)
            svc.feature_status("trial", cache)


def test_unknown_key_defaults_to_public():
    assert svc.feature_status("not-registered") == "public"


def test_can_manage_default_is_superuser_only(user, admin):
    assert not svc.can_manage(user)
    assert svc.can_manage(admin)
    from django.contrib.auth.models import AnonymousUser

    assert not svc.can_manage(AnonymousUser())


def test_can_manage_configurable(user, settings, django_user_model):
    settings.HUB_FEATURES = {**settings.HUB_FEATURES, "CAN_MANAGE": "tests.scope.can_manage"}
    boss = django_user_model.objects.create_user("boss", password="x")
    assert svc.can_manage(boss) and not svc.can_manage(user)


def test_usage_merged_per_day_and_scope(user):
    for _ in range(3):
        svc.record_usage(user, "a", "labs", "dev_page")
    svc.record_usage(user, None, "labs", "dev_page")
    svc.record_usage(user, "", "labs", "dev_page")
    assert FeatureUsageLog.objects.count() == 2
    assert FeatureUsageLog.objects.get(scope_key="a").count == 3
    s = svc.usage_summary()["labs"]
    assert s["count"] == 5 and s["users"] == 1 and s["scopes"] == 1


def test_release_overview_lists_every_feature(admin):
    svc.set_status("labs", "public", [], "x", admin)
    rows = {r["feature"].key: r for r in svc.release_overview()}
    assert set(rows) == {"pub", "labs", "trial", "beta_report"}
    assert rows["labs"]["overridden"] and rows["labs"]["status"] == "public"
    assert not rows["trial"]["overridden"] and rows["trial"]["status"] == "dev"
