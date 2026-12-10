import pytest
from django.core.exceptions import ImproperlyConfigured

from hub_features.releases import registry
from hub_features.releases.registry import Feature, build_registry, load_registry

pytestmark = pytest.mark.django_db


def test_load_registry_indexes_urls_and_adds_manage_page_to_core():
    reg = load_registry()
    assert reg.url_to_feature["dev_page"] == "labs"
    assert registry.MANAGE_URL_NAME in reg.core_urls
    assert "core_page" in reg.core_urls
    assert reg.features["labs"].default_status == "dev"


def test_registry_is_cached_per_module():
    assert load_registry() is load_registry()


def test_url_in_two_features_is_an_error(settings):
    settings.HUB_FEATURES = {"REGISTRY": "tests.registry_dup"}
    with pytest.raises(ImproperlyConfigured, match="two features"):
        load_registry()


def test_url_both_core_and_feature_is_an_error():
    with pytest.raises(ImproperlyConfigured, match="core"):
        build_registry([Feature("a", "A", ("x",))], {"x"})


def test_invalid_default_status_and_duplicate_key():
    with pytest.raises(ImproperlyConfigured, match="default_status"):
        build_registry([Feature("a", "A", (), "beta")], set())
    with pytest.raises(ImproperlyConfigured, match="twice"):
        build_registry([Feature("a", "A", ()), Feature("a", "B", ())], set())


def test_missing_registry_setting(settings):
    settings.HUB_FEATURES = {}
    with pytest.raises(ImproperlyConfigured, match="REGISTRY"):
        load_registry()
