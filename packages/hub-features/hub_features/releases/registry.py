"""Feature registry: which URL names belong to which feature, and each feature's default status."""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import import_module

from django.core.exceptions import ImproperlyConfigured

from . import conf

DEV = "dev"
PILOT = "pilot"
PUBLIC = "public"
STATUSES = (DEV, PILOT, PUBLIC)
STATUS_LABELS = {DEV: "Chỉ dev", PILOT: "Chạy thử (pilot)", PUBLIC: "Phát hành"}

#: URL name of the management page; always open (added to core automatically).
MANAGE_URL_NAME = "hub_features_releases:releases"


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    urls: tuple[str, ...]
    default_status: str = DEV


@dataclass(frozen=True)
class Registry:
    features: dict[str, Feature]
    core_urls: frozenset[str]
    url_to_feature: dict[str, str] = field(default_factory=dict)


_cache: dict[str, Registry] = {}


def clear_cache() -> None:
    """Forget loaded registries (tests that swap the registry module or its contents)."""
    _cache.clear()


def build_registry(features, core_urls) -> Registry:
    """Validate and index ``features`` (dict or iterable of Feature) and ``core_urls``."""
    items = list(features.values()) if isinstance(features, dict) else list(features)
    by_key: dict[str, Feature] = {}
    url_to_feature: dict[str, str] = {}
    for feature in items:
        if feature.key in by_key:
            raise ImproperlyConfigured(f"Feature key declared twice: {feature.key}")
        if feature.default_status not in STATUSES:
            raise ImproperlyConfigured(
                f"Feature {feature.key}: invalid default_status {feature.default_status!r}"
            )
        by_key[feature.key] = feature
        for url in feature.urls:
            if url in url_to_feature:
                raise ImproperlyConfigured(
                    f"URL name {url!r} belongs to two features: {url_to_feature[url]} and {feature.key}"
                )
            url_to_feature[url] = feature.key
    core = frozenset(core_urls) | {MANAGE_URL_NAME}
    clash = sorted(core & set(url_to_feature))
    if clash:
        raise ImproperlyConfigured(f"URL names both core and in a feature: {clash}")
    return Registry(by_key, core, url_to_feature)


def load_registry() -> Registry:
    """Registry from the module named by ``HUB_FEATURES["REGISTRY"]`` (cached per module path)."""
    path = conf.registry_path()
    if path not in _cache:
        module = import_module(path)
        for name in ("FEATURES", "CORE_URLS"):
            if not hasattr(module, name):
                raise ImproperlyConfigured(f"Registry module {path} must define {name}.")
        _cache[path] = build_registry(module.FEATURES, module.CORE_URLS)
    return _cache[path]
