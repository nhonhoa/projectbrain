"""Menu registry helpers.

A registry is a tuple of group nodes ``{label, icon, children}``. A page node is
``{label, menu_label?, icon, url_name, feature, gate?, brief, desc, keywords, children?, divider?}``.
"""

from __future__ import annotations

import re

from . import conf

PATH_SEPARATOR = " › "


def anchor_for(url_name: str) -> str:
    """Slug of a url name, used as the ``id`` of its entry in the guide page."""
    return re.sub(r"[^a-z0-9]+", "-", url_name.lower()).strip("-")


def iter_pages(nodes, trail=()):
    """Yield ``(node, trail)`` for every node below ``nodes`` that has a ``url_name`` (depth first)."""
    for node in nodes:
        label = node.get("label", "")
        if node.get("url_name"):
            yield node, trail
        yield from iter_pages(node.get("children") or (), trail + (label,))


def all_groups() -> tuple:
    """Menu groups followed by the extra-pages groups."""
    return conf.menu() + conf.extra_groups()


def all_pages():
    """Every page node (menu and extra pages) as ``(node, trail)``; the trail starts with the group label."""
    for group in all_groups():
        yield from iter_pages(group.get("children") or (), (group.get("label", ""),))


def menu_pages():
    """Page nodes of ``MENU`` only."""
    for group in conf.menu():
        yield from iter_pages(group.get("children") or (), (group.get("label", ""),))


def iter_nodes(nodes):
    """Every node (groups and pages, any depth) of ``nodes``."""
    for node in nodes:
        yield node
        yield from iter_nodes(node.get("children") or ())
