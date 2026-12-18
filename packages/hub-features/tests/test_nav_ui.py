import json
import re

import pytest
from django.apps import apps
from django.contrib.auth.models import AnonymousUser
from django.template import Context, Template
from django.test import RequestFactory

from hub_features.releases import services as releases
from hub_features.releases.testing import set_dev_mode

pytestmark = pytest.mark.django_db
ALL = "orders.view,orders.export,orders.print,stock.view,admin.settings"


def page(client, path="/nav-page/", codes=ALL):
    return client.get(path, HTTP_X_CODES=codes)


def entries_of(html):
    return json.loads(re.search(r'<script id="hub-nav-search-data"[^>]*>(.*?)</script>', html, re.S).group(1))


def test_navbar_renders_menu_with_non_clickable_label(user_client):
    html = page(user_client, codes="orders.export").content.decode()
    assert '<span class="dropdown-header hub-nav-label">' in html and "Order list" in html
    assert 'href="/n/exports/"' in html and 'href="/n/orders/"' not in html
    assert "bi bi-cart" in html and "dropdown-divider" in html


def test_context_processor_only_for_signed_in_users(user_client):
    from hub_features.nav.context_processors import nav

    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    assert nav(request) == {}
    response = page(user_client)
    assert response.context["hub_nav_menu"] and response.context["hub_nav_search_entries"]


def test_search_block_has_entries_script_and_guide_link(user_client):
    html = page(user_client, codes="stock.view").content.decode()
    assert "data-hub-nav-search" in html and 'data-guide-url="/guide/"' in html
    assert "hub_features/nav/search.js" in html and "hub_features/nav/nav.css" in html
    labels = [e["label"] for e in entries_of(html)]
    assert "Inventory" in labels and "Settings" not in labels and "Orders" not in labels


def test_search_tag_renders_nothing_for_anonymous():
    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    out = Template("{% load hub_nav %}{% hub_nav_search %}").render(Context({"request": request}))
    assert out.strip() == ""


def test_labels_are_escaped_in_html_and_json(nav_settings, user_client):
    node = {"label": "<b>Hot</b>", "url_name": "nav_customers", "feature": None, "brief": "</script><i>",
            "desc": "<u>d</u>", "keywords": ("k",)}
    nav_settings(MENU=({"label": "G&G", "children": (node,)},), EXTRA_PAGES=None)
    html = page(user_client).content.decode()
    assert "<b>Hot</b>" not in html and "&lt;b&gt;Hot&lt;/b&gt;" in html and "G&amp;G" in html
    assert "</script><i>" not in html
    assert entries_of(html)[0]["label"] == "<b>Hot</b>"
    guide = user_client.get("/guide/", HTTP_X_CODES=ALL).content.decode()
    assert "<u>d</u>" not in guide and "&lt;u&gt;d&lt;/u&gt;" in guide


def test_guide_requires_login(client):
    assert client.get("/guide/").status_code == 302


def test_guide_has_anchors_and_only_allowed_items(user_client):
    html = page(user_client, "/guide/", "orders.view,orders.export").content.decode()
    assert 'id="nav-orders"' in html and 'id="nav-exports"' in html and 'id="nav-customers"' in html
    assert 'id="nav-profile"' in html  # extra pages
    assert 'id="nav-inventory"' not in html and 'id="nav-settings"' not in html
    assert "Change the shop" not in html
    assert "Sales › Orders" in html
    assert 'class="hub-nav-badge badge text-bg-light">purchase' in html
    assert "hub-nav-guide__filter" in html and "hub_features/nav/guide.js" in html
    assert '<html>' in html  # wrapped in the base template


def test_guide_base_template_and_block_are_configurable(nav_settings, user_client):
    nav_settings(BASE_TEMPLATE="alt_base.html", CONTENT_BLOCK="main")
    html = page(user_client, "/guide/").content.decode()
    assert "hub-nav-guide" in html and "hub-feat-toggle" not in html


def test_guide_falls_back_to_the_releases_base_template(settings, user_client):
    settings.HUB_FEATURES = {
        **settings.HUB_FEATURES, "BASE_TEMPLATE": "alt_base.html", "CONTENT_BLOCK": "main",
        "NAV": {**settings.HUB_FEATURES["NAV"]},
    }
    assert "hub-nav-guide" in page(user_client, "/guide/").content.decode()


# ---- releases integration ----
def test_release_gate_hides_unreleased_pages_everywhere(user_client, admin):
    html = page(user_client, "/guide/", "stock.view").content.decode()
    assert 'id="nav-inventory"' in html and 'id="nav-beta"' not in html
    assert "Beta report" not in page(user_client, codes="stock.view").content.decode()
    set_dev_mode(user_client, True)
    assert 'id="nav-beta"' in page(user_client, "/guide/", "stock.view").content.decode()
    set_dev_mode(user_client, False)
    releases.set_status("beta_report", "public", [], "released", admin)
    assert 'id="nav-beta"' in page(user_client, "/guide/", "stock.view").content.decode()
    labels = [e["label"] for e in entries_of(page(user_client, codes="stock.view").content.decode())]
    assert "Beta report" in labels


def test_works_without_the_releases_app(monkeypatch, user_client):
    real = apps.is_installed
    monkeypatch.setattr(
        apps, "is_installed", lambda name: False if name == "hub_features.releases" else real(name)
    )
    assert 'id="nav-beta"' in page(user_client, "/guide/", "stock.view").content.decode()


def test_texts_are_overridable_in_search_and_guide(nav_settings, user_client):
    nav_settings(TEXT={
        "search_placeholder": "Tim chuc nang", "search_empty": "Khong co",
        "search_guide_link": "Mo huong dan",
        "guide_title": "Huong dan", "guide_count": "{count} chuc nang", "guide_filter": "Loc",
        "guide_empty": "Khong khop", "guide_permalink": "Lien ket {label}",
    })
    html = page(user_client, codes="stock.view").content.decode()
    assert 'placeholder="Tim chuc nang"' in html
    assert 'data-empty-text="Khong co"' in html and 'data-guide-text="Mo huong dan"' in html
    guide = page(user_client, "/guide/", "stock.view").content.decode()
    assert "<h1>Huong dan</h1>" in guide and "<p>3 chuc nang</p>" in guide
    assert 'placeholder="Loc"' in guide and "Khong khop" in guide
    assert 'aria-label="Lien ket Inventory"' in guide
    assert "User guide" not in guide


def test_default_texts_are_english(user_client):
    guide = page(user_client, "/guide/", "stock.view").content.decode()
    assert "<h1>User guide</h1>" in guide and "3 features available to you." in guide
    assert 'placeholder="Filter the guide"' in guide and "No feature matches your filter." in guide
    assert 'placeholder="Search features (Ctrl+K)"' in page(user_client).content.decode()


def test_guide_url_name_is_configurable(nav_settings, user_client):
    nav_settings(GUIDE_URL_NAME="nav_profile")
    assert 'data-guide-url="/n/profile/"' in page(user_client, codes="stock.view").content.decode()
    nav_settings(GUIDE_URL_NAME="no_such_route")
    assert 'data-guide-url=""' in page(user_client, codes="stock.view").content.decode()
