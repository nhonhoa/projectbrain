"""Settings accessor: one dict ``HUB_FEATURES`` with defaults."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string

DEFAULTS = {
    "REGISTRY": None,
    "CAN_MANAGE": None,
    "SCOPE": None,
    "HTMX_ERROR": None,
    "BASE_TEMPLATE": "base.html",
    "CONTENT_BLOCK": "content",
    "SESSION_KEY": "hub_features_dev_mode",
    "QUERY_PARAM": "mode",
    "USAGE_LOG": True,
}


def get(name: str):
    """Value of ``HUB_FEATURES[name]`` or its default."""
    if name not in DEFAULTS:
        raise KeyError(f"Unknown HUB_FEATURES key: {name}")
    return (getattr(settings, "HUB_FEATURES", None) or {}).get(name, DEFAULTS[name])


def registry_path() -> str:
    path = get("REGISTRY")
    if not path:
        raise ImproperlyConfigured(
            'HUB_FEATURES["REGISTRY"] is required (dotted path of the registry module).'
        )
    return path


def scope_config() -> dict | None:
    """``{"current": ..., "choices": ...}`` or None when pilot scopes are not used."""
    scope = get("SCOPE")
    if not scope:
        return None
    if not scope.get("current") or not scope.get("choices"):
        raise ImproperlyConfigured('HUB_FEATURES["SCOPE"] needs both "current" and "choices".')
    return scope


def load_callable(value):
    """A dotted path or a callable -> callable."""
    return import_string(value) if isinstance(value, str) else value
