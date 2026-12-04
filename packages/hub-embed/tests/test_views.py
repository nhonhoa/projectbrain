import pytest

pytest.importorskip("django")

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import RequestFactory

from hub_embed.tokens import issue_launch_token
from hub_embed.views import issue_launch_url

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear():
    cache.clear()


def test_bad_token_renders_embeddable_404(client):
    response = client.get("/embed/garbage/")
    assert response.status_code == 404
    assert "X-Frame-Options" not in response
    assert "Làm mới".encode() in response.content


def test_valid_get_loads_user(client):
    user = get_user_model().objects.create_user("alice")
    token = issue_launch_token({"user_id": user.pk}, mode="demo")
    response = client.get(f"/embed/{token}/")
    assert response.status_code == 200 and response.content == b"user=alice"
    assert "X-Frame-Options" not in response


def test_inactive_user_becomes_none(client):
    user = get_user_model().objects.create_user("alice", is_active=False)
    token = issue_launch_token({"user_id": user.pk}, mode="demo")
    assert client.get(f"/embed/{token}/").content == b"user=none"


def test_wrong_mode_is_404(client):
    token = issue_launch_token({}, mode="other")
    assert client.get(f"/embed/{token}/").status_code == 404


def test_post_exception_is_embeddable_500(client):
    token = issue_launch_token({}, mode="demo")
    response = client.post(f"/embed/{token}/", {"boom": "1"})
    assert response.status_code == 500
    assert "X-Frame-Options" not in response


def test_get_exception_is_embeddable_500(client):
    token = issue_launch_token({}, mode="demo")
    response = client.get(f"/embed/{token}/?boom=1")
    assert response.status_code == 500
    assert "X-Frame-Options" not in response


def test_permission_denied_is_embeddable_403(client):
    token = issue_launch_token({}, mode="demo")
    response = client.post(f"/embed/{token}/", {"deny": "1"})
    assert response.status_code == 403
    assert "X-Frame-Options" not in response


def test_issue_launch_url():
    request = RequestFactory().get("/")
    url = issue_launch_url(request, "demo-embed", {"a": 1}, mode="demo")
    assert url.startswith("http://testserver/embed/") and url.endswith("/")
