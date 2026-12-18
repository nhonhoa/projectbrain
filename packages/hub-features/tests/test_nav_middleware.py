import pytest

from hub_features.releases.testing import set_dev_mode

pytestmark = pytest.mark.django_db


def get(client, path, codes=""):
    return client.get(path, HTTP_X_CODES=codes)


def test_403_without_any_mapped_code(user_client):
    assert get(user_client, "/n/orders/").status_code == 403
    assert get(user_client, "/n/orders/", "stock.view").status_code == 403


def test_pass_when_the_user_holds_one_of_the_codes(user_client):
    assert get(user_client, "/n/orders/", "orders.view").status_code == 200
    assert get(user_client, "/n/labels/", "orders.view").status_code == 200  # dict form with url_names


def test_iterable_form_of_permissions(user_client):
    assert get(user_client, "/n/exports/", "orders.view").status_code == 403
    assert get(user_client, "/n/exports/", "orders.export").status_code == 200


def test_public_and_unmapped_routes_pass(user_client):
    assert get(user_client, "/n/customers/").status_code == 200  # PUBLIC_URL_NAMES
    assert get(user_client, "/public/").status_code == 200  # in no PERMISSIONS entry


def test_anonymous_passes_to_the_view(client):
    assert get(client, "/n/orders/").status_code == 200


def test_route_in_two_codes_needs_only_one(nav_settings, user_client):
    nav_settings(PERMISSIONS={"a": ["nav_orders"], "b": {"url_names": ["nav_orders"]}})
    assert get(user_client, "/n/orders/", "b").status_code == 200
    assert get(user_client, "/n/orders/", "c").status_code == 403


def test_release_gate_still_applies(user_client):
    assert get(user_client, "/n/beta/", "stock.view").status_code == 404
    set_dev_mode(user_client, True)
    assert get(user_client, "/n/beta/", "stock.view").status_code == 200


def test_403_message_is_configurable(nav_settings, user_client):
    assert b"permission" in get(user_client, "/n/orders/").content
    nav_settings(FORBIDDEN_MESSAGE="Ban khong co quyen.")
    response = get(user_client, "/n/orders/")
    assert response.status_code == 403 and response.content == b"Ban khong co quyen."
    nav_settings(TEXT={"forbidden": "Khong duoc phep."})
    assert get(user_client, "/n/orders/").content == b"Khong duoc phep."


def test_403_view_is_configurable(nav_settings, user_client):
    nav_settings(FORBIDDEN_VIEW="tests.nav_conf.forbidden_view", FORBIDDEN_MESSAGE="ignored")
    response = get(user_client, "/n/orders/")
    assert response.status_code == 418
    assert response.content == b"nav_orders:orders.view"


def test_block_is_logged(user_client, caplog):
    with caplog.at_level("WARNING", logger="hub_features.nav"):
        get(user_client, "/n/labels/")
    record = [r for r in caplog.records if r.name == "hub_features.nav"][-1]
    assert record.name == "hub_features.nav"
    message = record.getMessage()
    assert "worker" in message and "nav_labels" in message and "orders.view" in message
