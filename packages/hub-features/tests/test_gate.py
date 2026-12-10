import pytest
from django.urls import reverse

from hub_features.releases import services as svc
from hub_features.releases.models import FeatureUsageLog
from hub_features.releases.testing import set_dev_mode

pytestmark = pytest.mark.django_db
GATED = "Tính năng đang thử nghiệm"


def test_dev_feature_blocked_in_normal_mode(user_client):
    r = user_client.get(reverse("dev_page"))
    assert r.status_code == 404
    body = r.content.decode()
    assert GATED in body and "?mode=dev" in body and "<html" in body


def test_dev_feature_htmx_default_error(user_client):
    r = user_client.get(reverse("dev_page"), HTTP_HX_REQUEST="true")
    assert r.status_code == 200
    body = r.content.decode()
    assert "đang thử nghiệm" in body and "<html" not in body


def test_htmx_error_handler_is_configurable(user_client, settings):
    settings.HUB_FEATURES = {**settings.HUB_FEATURES, "HTMX_ERROR": "tests.scope.htmx_error"}
    r = user_client.get(reverse("dev_page"), HTTP_HX_REQUEST="true")
    assert r.content.decode().startswith("CUSTOM:")


def test_mode_dev_saves_session_and_redirects_without_param(user_client):
    r = user_client.get("/dev/?mode=dev&ym=2026-01")
    assert r.status_code == 302 and r["Location"] == "/dev/?ym=2026-01"
    assert user_client.session["hub_features_dev_mode"] is True
    assert user_client.get(reverse("dev_page")).status_code == 200


def test_mode_normal_turns_dev_off(user_client):
    set_dev_mode(user_client, True)
    r = user_client.get("/dev/?mode=normal")
    assert r.status_code == 302 and r["Location"] == "/dev/"
    assert user_client.session["hub_features_dev_mode"] is False
    assert user_client.get(reverse("dev_page")).status_code == 404


def test_mode_ignored_when_anonymous(client):
    r = client.get("/dev/?mode=dev")
    assert "hub_features_dev_mode" not in client.session
    assert r.status_code == 200  # anonymous: the gate does not apply, the view decides


def test_session_key_and_query_param_are_configurable(user_client, settings):
    settings.HUB_FEATURES = {**settings.HUB_FEATURES, "SESSION_KEY": "k", "QUERY_PARAM": "m"}
    assert user_client.get("/dev/?m=dev").status_code == 302
    assert user_client.session["k"] is True
    user_client.get("/dev/?m=normal")
    assert user_client.get("/dev/?mode=dev").status_code == 404  # old param no longer special


def test_public_and_core_always_open(user_client, monkeypatch):
    monkeypatch.setattr(svc, "feature_status", lambda *a, **k: "dev")
    assert user_client.get(reverse("public_page")).status_code == 200
    assert user_client.get(reverse("core_page")).status_code == 200


def test_unnamed_url_passes(user_client):
    assert user_client.get("/unnamed/").status_code == 200


def test_dev_mode_does_not_grant_permission(client, user, admin):
    # the manage page keeps its own check even in dev mode
    client.force_login(user)
    set_dev_mode(client, True)
    assert client.get(reverse("hub_features_releases:releases")).status_code == 403


def test_public_override_opens_for_everyone(user_client, admin):
    svc.set_status("labs", "public", [], "verified", admin)
    assert user_client.get(reverse("dev_page")).status_code == 200


def test_usage_logged_for_non_public_only(user_client):
    set_dev_mode(user_client, True)
    user_client.get(reverse("dev_page"))
    user_client.get(reverse("public_page"))
    assert FeatureUsageLog.objects.filter(feature_key="labs").count() == 1
    assert not FeatureUsageLog.objects.filter(feature_key="pub").exists()


def test_usage_log_can_be_disabled(user_client, settings):
    settings.HUB_FEATURES = {**settings.HUB_FEATURES, "USAGE_LOG": False}
    set_dev_mode(user_client, True)
    user_client.get(reverse("dev_page"))
    assert not FeatureUsageLog.objects.exists()


def test_usage_failure_does_not_block(user_client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(svc, "record_usage", boom)
    set_dev_mode(user_client, True)
    assert user_client.get(reverse("dev_page")).status_code == 200
