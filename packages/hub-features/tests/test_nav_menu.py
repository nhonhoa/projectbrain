import pytest
from django.test import RequestFactory

from hub_features.nav import services
from hub_features.nav.registry import anchor_for

pytestmark = pytest.mark.django_db

ALL = frozenset({"orders.view", "orders.export", "orders.print", "stock.view", "admin.settings"})


def labels(nodes):
    return [n["label"] for n in nodes]


def test_full_menu_tree_and_urls():
    menu = services.build_menu(ALL)
    assert labels(menu) == ["Sales", "Stock", "Admin"]
    orders, customers = menu[0]["children"]
    assert orders["url"] == "/n/orders/" and orders["menu_label"] == "Order list"
    assert labels(orders["children"]) == ["Order exports", "Packing labels"]
    assert customers["divider"] is True and customers["menu_label"] == "Customers"


def test_hidden_parent_with_visible_child_becomes_a_label():
    menu = services.build_menu({"orders.export"})
    assert labels(menu) == ["Sales"]  # Stock and Admin groups are empty and dropped
    orders, customers = menu[0]["children"]
    assert orders["url"] == "" and labels(orders["children"]) == ["Order exports"]
    assert orders["children"][0]["url"] == "/n/exports/"
    assert customers["url"] == "/n/customers/"  # feature None: any signed-in user


def test_gate_must_also_be_allowed():
    only_view = services.build_menu({"orders.view"})[0]["children"][0]
    assert labels(only_view["children"]) == []
    with_gate = services.build_menu({"orders.view", "orders.print"})[0]["children"][0]
    assert labels(with_gate["children"]) == ["Packing labels"]
    gate_only = services.build_menu({"orders.print"})[0]["children"]
    assert labels(gate_only) == ["Customers"]  # the gate alone does not satisfy ``feature``


def test_empty_groups_are_dropped_and_no_codes_keeps_open_pages_only():
    menu = services.build_menu(frozenset())
    assert labels(menu) == ["Sales"] and labels(menu[0]["children"]) == ["Customers"]


def test_visible_callback_hides_nodes():
    menu = services.build_menu(ALL, lambda name: name != "nav_inventory")
    stock = [g for g in menu if g["label"] == "Stock"][0]
    assert labels(stock["children"]) == ["Beta report"]


def test_catalog_paths_and_extra_pages():
    catalog = services.build_catalog(ALL)
    assert [g["label"] for g in catalog] == ["Sales", "Stock", "Admin", "Account"]
    sales = {i["label"]: i for i in catalog[0]["items"]}
    assert sales["Orders"]["path"] == "Sales"
    assert sales["Order exports"]["path"] == "Sales › Orders"
    assert sales["Orders"]["anchor"] == "nav-orders"
    assert sales["Orders"]["keywords"] == ("order", "purchase", "invoice")
    assert "desc" in sales["Orders"] and sales["Orders"]["url"] == "/n/orders/"
    assert catalog[-1]["items"][0]["url_name"] == "nav_profile"


def test_catalog_lists_children_of_a_hidden_parent():
    catalog = services.build_catalog({"orders.export"})
    items = {i["label"]: i for i in catalog[0]["items"]}
    assert "Orders" not in items and items["Order exports"]["path"] == "Sales › Orders"
    assert [g["label"] for g in catalog] == ["Sales", "Account"]


def test_extra_pages_are_not_in_the_menu():
    assert "Account" not in labels(services.build_menu(ALL))


def test_search_entries_respect_permission_and_skip_desc():
    entries = services.build_search_entries({"stock.view"}, lambda n: n != "nav_beta")
    assert [e["label"] for e in entries] == ["Customers", "Inventory", "Profile"]
    assert set(entries[1]) == {"label", "url", "brief", "path", "keywords"}
    assert entries[1]["keywords"] == ["stock", "warehouse"] and entries[1]["path"] == "Stock"
    assert "Settings" not in [e["label"] for e in services.build_search_entries(frozenset())]


def test_anchor_for_namespaced_names():
    assert anchor_for("billing:invoice_list") == "billing-invoice-list"


def test_allowed_codes_hook_is_cached_on_the_request(nav_settings):
    nav_settings(ALLOWED_CODES="tests.test_nav_menu.counting_hook")
    counting_hook.calls = 0
    request = RequestFactory().get("/")
    first = services.allowed_codes(request)
    assert services.allowed_codes(request) == first == {"orders.view"}
    assert counting_hook.calls == 1


def counting_hook(request):
    counting_hook.calls += 1
    return ["orders.view"]


def test_allowed_codes_hook_is_required(nav_settings):
    from django.core.exceptions import ImproperlyConfigured

    nav_settings(ALLOWED_CODES=None)
    with pytest.raises(ImproperlyConfigured, match="ALLOWED_CODES"):
        services.allowed_codes(RequestFactory().get("/"))


def test_menu_and_extra_pages_may_be_inline(nav_settings):
    node = {"label": "Home", "url_name": "nav_customers", "feature": None, "brief": "b", "desc": "d",
            "keywords": ("k",)}
    nav_settings(MENU=({"label": "G", "children": (node,)},), EXTRA_PAGES=None)
    assert labels(services.build_menu(frozenset())) == ["G"]
    assert [g["label"] for g in services.build_catalog(frozenset())] == ["G"]
