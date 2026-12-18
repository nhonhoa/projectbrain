from pathlib import Path

import pytest

from hub_features.nav import testing as t

pytestmark = pytest.mark.django_db
URLCONF = "tests.nav_urls"
HARDCODED = Path(__file__).parent / "templates" / "hardcoded.html"


ALL_CODES = {"orders.view", "orders.export", "orders.print", "stock.view", "admin.settings"}
ALL_PAGES = {"nav_orders", "nav_exports", "nav_labels", "nav_inventory", "nav_beta", "nav_settings"}


def node(**kw):
    base = {"label": "P", "url_name": "nav_customers", "feature": None, "brief": "b", "desc": "d",
            "keywords": ("k",)}
    return {**base, **kw}


def menu_of(*nodes):
    return ({"label": "G", "children": tuple(nodes)},)


def test_clean_setup_has_no_problems():
    assert t.unclassified_url_names(URLCONF) == []
    assert t.codes_missing_from_menu() == []
    assert t.menu_codes_missing_from_permissions() == []
    assert t.unreversible_url_names() == []
    assert t.incomplete_pages() == []
    assert t.bad_keywords() == []
    assert t.pages_missing_from_menu(URLCONF) == []
    t.assert_nav_consistent(urlconf=URLCONF)


def test_unclassified_route(nav_settings):
    nav_settings(PUBLIC_URL_NAMES=set())
    problems = t.unclassified_url_names(URLCONF)
    assert problems == ["url name in neither PERMISSIONS nor PUBLIC_URL_NAMES: nav_customers",
                        "url name in neither PERMISSIONS nor PUBLIC_URL_NAMES: nav_profile"]
    with pytest.raises(AssertionError, match="nav_profile"):
        t.assert_all_urls_classified(URLCONF)


def test_permission_code_not_in_menu(nav_settings):
    nav_settings(PERMISSIONS={"orders.view": ["nav_orders"], "lonely": ["nav_settings"]})
    assert any("lonely" in p for p in t.codes_missing_from_menu())
    assert t.codes_missing_from_menu(exempt={"lonely", "stock.view", "admin.settings"}) == []
    with pytest.raises(AssertionError, match="lonely"):
        t.assert_codes_in_menu()


def test_menu_code_not_in_permissions(nav_settings):
    nav_settings(MENU=menu_of(node(feature="ghost", gate="phantom")))
    problems = t.menu_codes_missing_from_permissions()
    assert len(problems) == 2 and "ghost" in problems[0] and "phantom" in problems[1]
    with pytest.raises(AssertionError, match="ghost"):
        t.assert_menu_codes_known()


def test_url_name_that_does_not_reverse(nav_settings):
    nav_settings(MENU=menu_of(node(url_name="no_such_route")))
    assert t.unreversible_url_names() == ["url_name does not reverse: no_such_route"]
    with pytest.raises(AssertionError, match="no_such_route"):
        t.assert_urls_reverse()


def test_page_without_brief_desc_keywords(nav_settings):
    nav_settings(MENU=menu_of(node(brief="", desc="", keywords=())), EXTRA_PAGES=None)
    assert t.incomplete_pages() == [
        "nav_customers: empty brief", "nav_customers: empty desc", "nav_customers: empty keywords"]
    with pytest.raises(AssertionError, match="empty desc"):
        t.assert_pages_complete()


def test_keywords_must_be_unaccented_lowercase(nav_settings):
    nav_settings(MENU=menu_of(node(keywords=("fine", "Café", "UPPER", "đường"))), EXTRA_PAGES=None)
    problems = t.bad_keywords()
    assert len(problems) == 3 and not any("fine" in p for p in problems)
    with pytest.raises(AssertionError, match="UPPER"):
        t.assert_keywords_normalized()


def test_hardcoded_menu_links_in_a_template():
    problems = t.hardcoded_menu_links([HARDCODED])
    assert [p.rsplit(" ", 1)[1] for p in problems] == ["nav_orders", "nav_inventory", "nav_exports"]
    assert ":1:" in problems[0] and ":2:" in problems[1]
    allowed = ("nav_orders", "nav_inventory", "nav_exports")
    assert t.hardcoded_menu_links([HARDCODED], allowed_url_names=allowed) == []
    with pytest.raises(AssertionError, match="hardcoded"):
        t.assert_no_hardcoded_menu_links([HARDCODED])


def test_pages_missing_from_menu_skips_args_post_only_and_exempt():
    problems = t.pages_missing_from_menu("tests.urls_nav_args")
    assert problems == ["page in no MENU/EXTRA_PAGES node (add it or exempt it): nav_new"]
    assert t.pages_missing_from_menu("tests.urls_nav_args", exempt={"nav_new"}) == []
    with pytest.raises(AssertionError, match="nav_new"):
        t.assert_pages_in_menu("tests.urls_nav_args")


def test_assert_nav_consistent_reports_everything_at_once(nav_settings):
    nav_settings(MENU=menu_of(node(feature="ghost", keywords=("Bad",))), EXTRA_PAGES=None)
    with pytest.raises(AssertionError) as info:
        t.assert_nav_consistent(urlconf=URLCONF, template_files=[HARDCODED])
    text = str(info.value)
    assert "ghost" in text and "Bad" in text and "nav_orders" in text


def test_exempt_gates_for_external_codes(nav_settings):
    nav_settings(MENU=menu_of(node(feature="ghost", gate="crm.sync")))
    assert len(t.menu_codes_missing_from_permissions()) == 2
    problems = t.menu_codes_missing_from_permissions(exempt_gates={"crm.sync"})
    assert len(problems) == 1 and "ghost" in problems[0]
    t.assert_menu_codes_known(exempt_gates={"ghost", "crm.sync"})
    with pytest.raises(AssertionError, match="ghost"):
        t.assert_nav_consistent(urlconf=URLCONF, exempt_gates={"crm.sync"}, exempt_codes=ALL_CODES,
                                exempt_pages=ALL_PAGES)
    t.assert_nav_consistent(urlconf=URLCONF, exempt_gates={"ghost", "crm.sync"}, exempt_codes=ALL_CODES,
                            exempt_pages=ALL_PAGES)


def test_external_codes_setting_is_the_default_exemption(nav_settings):
    nav_settings(MENU=menu_of(node(gate="crm.sync")), EXTERNAL_CODES=["crm.sync"])
    assert t.menu_codes_missing_from_permissions() == []
    assert len(t.menu_codes_missing_from_permissions(exempt_gates=())) == 1  # explicit value replaces it
    t.assert_nav_consistent(urlconf=URLCONF, exempt_codes=ALL_CODES, exempt_pages=ALL_PAGES)


def test_pages_missing_from_menu_public_only(nav_settings):
    assert t.pages_missing_from_menu("tests.urls_nav_args", public_only=True) == []
    t.assert_pages_in_menu("tests.urls_nav_args", public_only=True)
    nav_settings(MENU=menu_of(node()), EXTRA_PAGES=None)  # nav_profile is public and now in no node
    problems = t.pages_missing_from_menu("tests.urls_nav_args", public_only=True)
    assert problems == ["page in no MENU/EXTRA_PAGES node (add it or exempt it): nav_profile"]
    t.assert_pages_in_menu("tests.urls_nav_args", exempt={"nav_profile"}, public_only=True)


def test_pages_missing_from_menu_url_prefix():
    assert len(t.pages_missing_from_menu("tests.urls_nav_args", url_prefix="nav_n")) == 1
    assert len(t.pages_missing_from_menu("tests.urls_nav_args", url_prefix=("zzz", "nav_n"))) == 1
    assert t.pages_missing_from_menu("tests.urls_nav_args", url_prefix="api:") == []
    with pytest.raises(AssertionError, match="nav_new"):
        t.assert_pages_in_menu("tests.urls_nav_args", url_prefix="nav_")
    t.assert_pages_in_menu("tests.urls_nav_args", url_prefix="api:")
