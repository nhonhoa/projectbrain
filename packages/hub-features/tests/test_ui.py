import pytest
from django.template import Context, Template
from django.test import RequestFactory
from django.urls import reverse

from hub_features.releases.testing import set_dev_mode

pytestmark = pytest.mark.django_db
MANAGE = "hub_features_releases:releases"


def test_menu_hides_dev_feature_in_normal_mode(user_client):
    html = user_client.get(reverse("menu_page")).content.decode()
    assert "labs-link" not in html and "pub-link" in html
    assert "hub-feat-badge" not in html
    assert "hub-feat-toggle" not in html


def test_menu_shows_badge_and_toggle_in_dev_mode(user_client):
    set_dev_mode(user_client, True)
    html = user_client.get(reverse("menu_page")).content.decode()
    assert "labs-link" in html and "hub-feat-badge--dev" in html and ">DEV</span>" in html
    assert 'id="hub-feat-toggle"' in html and "mode=normal" in html
    assert "hub_features/releases.css" in html


def test_if_feature_hidden_for_anonymous():
    request = RequestFactory().get("/")
    from django.contrib.auth.models import AnonymousUser

    request.user = AnonymousUser()
    out = Template('{% load hub_features %}{% if_feature "pub" %}X{% endif_feature %}').render(
        Context({"request": request})
    )
    assert out == ""


def test_manage_page_only_for_manager(client, user, admin):
    client.force_login(user)
    assert client.get(reverse(MANAGE)).status_code == 403
    r = client.post(reverse(MANAGE), {"key": "labs", "status": "public", "note": "x"})
    assert r.status_code == 403
    client.force_login(admin)
    r = client.get(reverse(MANAGE))
    assert r.status_code == 200 and "Phát hành tính năng" in r.content.decode()


def test_manage_page_is_always_open_in_gate(client, admin):
    client.force_login(admin)
    assert client.get(reverse(MANAGE)).status_code == 200


def test_manage_post_changes_status(client, admin):
    client.force_login(admin)
    r = client.post(reverse(MANAGE), {"key": "labs", "status": "public", "note": "stable"})
    assert r.status_code == 302
    client.force_login(admin)
    assert client.get(reverse("dev_page")).status_code == 200


def test_manage_post_without_note_changes_nothing(client, admin):
    client.force_login(admin)
    client.post(reverse(MANAGE), {"key": "labs", "status": "public", "note": ""})
    assert client.get(reverse("dev_page")).status_code == 404


def test_manage_page_shows_scope_column_only_with_scope(client, admin, settings):
    client.force_login(admin)
    assert "pilot_scopes" not in client.get(reverse(MANAGE)).content.decode()
    settings.HUB_FEATURES = {
        **settings.HUB_FEATURES,
        "SCOPE": {"current": "tests.scope.current", "choices": "tests.scope.choices"},
    }
    html = client.get(reverse(MANAGE)).content.decode()
    assert 'name="pilot_scopes"' in html and "Alpha" in html


def test_content_block_is_configurable(client, admin, settings):
    settings.HUB_FEATURES = {
        **settings.HUB_FEATURES, "BASE_TEMPLATE": "alt_base.html", "CONTENT_BLOCK": "main",
    }
    client.force_login(admin)
    assert "Phát hành tính năng" in client.get(reverse(MANAGE)).content.decode()


def test_context_processor_flags(client, admin):
    client.force_login(admin)
    r = client.get(reverse(MANAGE))
    assert r.context["can_manage_releases"] is True and r.context["dev_mode"] is False
