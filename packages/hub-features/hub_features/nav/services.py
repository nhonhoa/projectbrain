"""Menu, guide catalog and search entries, filtered by the permission codes of the request."""

from __future__ import annotations

from django.apps import apps
from django.urls import reverse

from . import conf
from .registry import PATH_SEPARATOR, anchor_for

_ATTR = "_hub_nav_allowed"


def allowed_codes(request) -> frozenset[str]:
    """Permission codes of the request, from the project hook (cached on the request)."""
    cached = getattr(request, _ATTR, None)
    if cached is None:
        cached = frozenset(conf.allowed_codes_hook()(request) or ())
        setattr(request, _ATTR, cached)
    return cached


def release_filter(request):
    """``callable(url_name) -> bool`` from ``hub_features.releases``, or None when it is not installed."""
    if not apps.is_installed("hub_features.releases"):
        return None
    from hub_features.releases import services
    from hub_features.releases.middleware import feature_cache

    cache = feature_cache(request)
    scope = services.current_scope(request)
    dev_mode = getattr(request, "dev_mode", False)

    def visible(url_name):
        key = services.feature_for_url(url_name)
        return key is None or services.is_visible(request.user, scope, key, dev_mode, cache)

    return visible


def _node_ok(node, allowed, visible) -> bool:
    feature, gate = node.get("feature"), node.get("gate")
    if feature is not None and feature not in allowed:
        return False
    if gate is not None and gate not in allowed:
        return False
    url_name = node.get("url_name")
    return not (visible is not None and url_name and not visible(url_name))


def _menu_nodes(nodes, allowed, visible) -> list[dict]:
    out = []
    for node in nodes:
        children = _menu_nodes(node.get("children") or (), allowed, visible)
        ok = _node_ok(node, allowed, visible)
        url = reverse(node["url_name"]) if ok and node.get("url_name") else ""
        if not children and not url:
            continue  # hidden, or a label with nothing below it
        out.append({
            "label": node.get("label", ""),
            "menu_label": node.get("menu_label") or node.get("label", ""),
            "icon": node.get("icon", ""),
            "url": url,
            "url_name": node.get("url_name") or "",
            "divider": bool(node.get("divider")),
            "children": children,
        })
    return out


def build_menu(allowed, visible=None) -> list[dict]:
    """Navbar tree for ``allowed`` codes: ``[{label, menu_label, icon, url, url_name, divider, children}]``.

    A hidden node whose children survive stays with ``url=""`` (a non-clickable label); groups without a
    surviving child are dropped. ``visible`` is an optional ``callable(url_name) -> bool``.
    """
    return _menu_nodes(conf.menu(), allowed, visible)


def _collect(nodes, allowed, visible, trail, items) -> None:
    for node in nodes:
        if node.get("url_name") and _node_ok(node, allowed, visible):
            items.append({
                "label": node.get("label", ""),
                "icon": node.get("icon", ""),
                "url": reverse(node["url_name"]),
                "url_name": node["url_name"],
                "anchor": anchor_for(node["url_name"]),
                "brief": node.get("brief", ""),
                "desc": node.get("desc", ""),
                "keywords": tuple(node.get("keywords") or ()),
                "path": PATH_SEPARATOR.join(trail),
            })
        _collect(node.get("children") or (), allowed, visible, trail + (node.get("label", ""),), items)


def build_catalog(allowed, visible=None) -> list[dict]:
    """Guide data: ``[{label, icon, items: [item]}]``, item = ``{label, icon, url, url_name, anchor, brief,
    desc, keywords, path}``.

    Flat per group; children are listed even when their parent is hidden. ``EXTRA_PAGES`` come last.
    """
    groups = []
    for group in conf.menu() + conf.extra_groups():
        items: list[dict] = []
        _collect(group.get("children") or (), allowed, visible, (group.get("label", ""),), items)
        if items:
            groups.append({"label": group.get("label", ""), "icon": group.get("icon", ""), "items": items})
    return groups


def build_search_entries(allowed, visible=None) -> list[dict]:
    """Flat ``[{label, url, brief, path, keywords}]`` for the quick search (no long description)."""
    return [
        {k: item[k] for k in ("label", "url", "brief", "path")} | {"keywords": list(item["keywords"])}
        for group in build_catalog(allowed, visible)
        for item in group["items"]
    ]


# ---------- request-level helpers ----------
def menu_for(request) -> list[dict]:
    return build_menu(allowed_codes(request), release_filter(request))


def catalog_for(request) -> list[dict]:
    return build_catalog(allowed_codes(request), release_filter(request))


def search_entries_for(request) -> list[dict]:
    return build_search_entries(allowed_codes(request), release_filter(request))
