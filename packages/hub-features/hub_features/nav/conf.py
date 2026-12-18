"""Settings accessor: the ``NAV`` sub-dict of ``HUB_FEATURES``, with defaults."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils.module_loading import import_string
from django.utils.translation import gettext_lazy as _

DEFAULTS = {
    "MENU": (),
    "EXTRA_PAGES": None,
    "ALLOWED_CODES": None,
    "PERMISSIONS": None,
    "PUBLIC_URL_NAMES": (),
    "BASE_TEMPLATE": None,  # falls back to HUB_FEATURES["BASE_TEMPLATE"], then "base.html"
    "CONTENT_BLOCK": None,  # falls back to HUB_FEATURES["CONTENT_BLOCK"], then "content"
    "EXTERNAL_CODES": (),  # codes granted by an outside system: not expected in PERMISSIONS (test helpers)
    "TEXT": None,  # dict of UI strings overriding the translatable defaults (see TEXT_DEFAULTS)
    "GUIDE_URL_NAME": "hub_features_nav:guide",  # guide page the search footer links to
    "FORBIDDEN_MESSAGE": None,  # body of the middleware 403 (default: TEXT["forbidden"])
    "FORBIDDEN_VIEW": None,  # callable(request, url_name, codes) -> HttpResponse, replaces the 403 response
}

TEXT_DEFAULTS = {
    "search_placeholder": _("Search features (Ctrl+K)"),
    "search_empty": _("No matching feature."),
    "search_guide_link": _("Open the user guide"),
    "guide_title": _("User guide"),
    "guide_count": None,  # None: translatable "N feature(s) available to you."; else a string using {count}
    "guide_filter": _("Filter the guide"),
    "guide_empty": _("No feature matches your filter."),
    "guide_permalink": _("Link to {label}"),
    "forbidden": _("You do not have permission to open this page."),
}

_cache: dict[str, dict[str, frozenset[str]]] = {}


def clear_cache() -> None:
    """Forget the parsed ``PERMISSIONS`` map (tests that swap it)."""
    _cache.clear()


def _all() -> dict:
    return getattr(settings, "HUB_FEATURES", None) or {}


def get(name: str):
    """Value of ``HUB_FEATURES["NAV"][name]`` or its default."""
    if name not in DEFAULTS:
        raise KeyError(f"Unknown HUB_FEATURES['NAV'] key: {name}")
    value = (_all().get("NAV") or {}).get(name)
    if value is not None:
        return value
    if name == "BASE_TEMPLATE":
        return _all().get("BASE_TEMPLATE", "base.html")
    if name == "CONTENT_BLOCK":
        return _all().get("CONTENT_BLOCK", "content")
    return DEFAULTS[name]


def resolve(value):
    """A dotted path or the object itself -> object."""
    return import_string(value) if isinstance(value, str) else value


def menu() -> tuple:
    """The group nodes of ``MENU``."""
    return tuple(resolve(get("MENU")) or ())


def extra_groups() -> tuple:
    """``EXTRA_PAGES`` as a tuple of group nodes (a single group dict is accepted)."""
    value = resolve(get("EXTRA_PAGES"))
    if not value:
        return ()
    return (value,) if isinstance(value, dict) else tuple(value)


def allowed_codes_hook():
    path = get("ALLOWED_CODES")
    if not path:
        raise ImproperlyConfigured(
            'HUB_FEATURES["NAV"]["ALLOWED_CODES"] is required (callable(request) -> set of permission codes).'
        )
    return resolve(path)


def permissions() -> dict[str, frozenset[str]]:
    """``code -> frozenset(url_names)``.

    ``PERMISSIONS`` is a dict (or a dotted path to one) whose values are either
    ``{"url_names": [...], ...}`` or a plain iterable of url names.
    """
    raw = get("PERMISSIONS")
    if raw is None:
        return {}
    key = raw if isinstance(raw, str) else None
    if key is not None and key in _cache:
        return _cache[key]
    mapping = {}
    for code, value in (resolve(raw) or {}).items():
        names = value.get("url_names", ()) if isinstance(value, dict) else value
        mapping[code] = frozenset(names)
    if key is not None:
        _cache[key] = mapping
    return mapping


def public_url_names() -> frozenset[str]:
    return frozenset(resolve(get("PUBLIC_URL_NAMES")) or ())


def text(key: str, **params) -> str:
    """UI string ``key``: ``NAV["TEXT"][key]`` if set, else the translatable default. ``{name}`` placeholders
    are filled from ``params``.
    """
    if key not in TEXT_DEFAULTS:
        raise KeyError(f"Unknown NAV TEXT key: {key}")
    override = (get("TEXT") or {}).get(key)
    value = override if override is not None else TEXT_DEFAULTS[key]
    return str(value).format(**params) if params else str(value)


def external_codes() -> frozenset[str]:
    return frozenset(resolve(get("EXTERNAL_CODES")) or ())
