"""Test helpers for projects using the release gate.

In a ``conftest.py``: ``from hub_features.releases.testing import dev_mode_on_login  # noqa: F401``.
"""

from __future__ import annotations

import pytest
from django.urls import get_resolver
from django.urls.resolvers import URLResolver

from . import conf
from .registry import load_registry


def set_dev_mode(client, on: bool = True) -> None:
    """Switch dev mode on or off in the session of a logged-in test ``client``."""
    session = client.session
    session[conf.get("SESSION_KEY")] = bool(on)
    session.save()


@pytest.fixture
def dev_mode_on_login(monkeypatch):
    """Every ``client.force_login`` / ``login`` also turns dev mode on (tests of unreleased features).

    Does not loosen the gate in production code.
    """
    from django.test import Client

    def _wrap(name):
        original = getattr(Client, name)

        def patched(self, *args, **kwargs):
            result = original(self, *args, **kwargs)
            set_dev_mode(self, True)
            return result

        monkeypatch.setattr(Client, name, patched)

    _wrap("force_login")
    _wrap("login")


def unclassified_url_names(urlconf=None, ignore_namespaces=("admin",)) -> list[str]:
    """URL names (``namespace:name`` for namespaced ones) that are in no feature and not in ``CORE_URLS``.

    Unnamed patterns and the namespaces in ``ignore_namespaces`` are skipped.
    """
    registry = load_registry()
    known = set(registry.url_to_feature) | registry.core_urls
    found: set[str] = set()

    def walk(patterns, prefix):
        for p in patterns:
            if isinstance(p, URLResolver):
                if p.namespace in ignore_namespaces:
                    continue
                walk(p.url_patterns, prefix + (p.namespace + ":" if p.namespace else ""))
            elif p.name:
                found.add(prefix + p.name)

    walk(get_resolver(urlconf).url_patterns, "")
    return sorted(found - known)


def assert_all_urls_classified(urlconf=None, ignore_namespaces=("admin",)) -> None:
    missing = unclassified_url_names(urlconf, ignore_namespaces)
    assert not missing, f"URL names in no feature and not in CORE_URLS: {missing}"
