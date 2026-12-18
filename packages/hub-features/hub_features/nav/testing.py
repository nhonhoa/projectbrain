"""Consistency checks for projects using ``hub_features.nav``.

Each check returns a list of problem strings (empty = fine); each has an ``assert_*`` wrapper. Typical use,
one test in the project::

    from hub_features.nav.testing import assert_nav_consistent

    def test_nav():
        assert_nav_consistent(template_files=["templates/base.html"], exempt_pages={"home"})
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from django.urls import NoReverseMatch, get_resolver, reverse
from django.urls.resolvers import URLResolver

from . import conf
from .registry import all_pages, iter_nodes, menu_pages

DEFAULT_IGNORE_NAMESPACES = ("admin", "hub_features_nav")
_URL_TAG = re.compile(r"""\{%\s*url\s+(['"])([^'"]+)\1""")
_PAGE_FIELDS = ("brief", "desc", "keywords")


def _collect_url_names(urlconf, ignore_namespaces):
    """``{url_name: callback}`` for every named route (``namespace:name`` for namespaced ones)."""
    found: dict[str, object] = {}

    def walk(patterns, prefix):
        for p in patterns:
            if isinstance(p, URLResolver):
                if p.namespace in ignore_namespaces:
                    continue
                walk(p.url_patterns, prefix + (p.namespace + ":" if p.namespace else ""))
            elif p.name:
                found[prefix + p.name] = p.callback

    walk(get_resolver(urlconf).url_patterns, "")
    return found


def _fail(problems, header):
    assert not problems, header + ":\n  " + "\n  ".join(problems)


def _is_ascii_lower(text: str) -> bool:
    decomposed = unicodedata.normalize("NFD", text)
    return text == text.lower() and "đ" not in text and not any(unicodedata.combining(c) for c in decomposed)


# 1. every named route is in PERMISSIONS or PUBLIC_URL_NAMES
def unclassified_url_names(urlconf=None, ignore_namespaces=DEFAULT_IGNORE_NAMESPACES) -> list[str]:
    """Problems: named routes in neither ``PERMISSIONS`` nor ``PUBLIC_URL_NAMES``."""
    known = set(conf.public_url_names())
    for names in conf.permissions().values():
        known |= names
    found = _collect_url_names(urlconf, ignore_namespaces)
    return [f"url name in neither PERMISSIONS nor PUBLIC_URL_NAMES: {n}" for n in sorted(set(found) - known)]


def assert_all_urls_classified(urlconf=None, ignore_namespaces=DEFAULT_IGNORE_NAMESPACES) -> None:
    _fail(unclassified_url_names(urlconf, ignore_namespaces), "Unclassified URL names")


# 2. every permission code appears in the menu
def codes_missing_from_menu(exempt=()) -> list[str]:
    """Problems: codes of ``PERMISSIONS`` used by no ``feature`` or ``gate`` of ``MENU`` / ``EXTRA_PAGES``."""
    used = set()
    for group in conf.menu() + conf.extra_groups():
        for node in iter_nodes([group]):
            used |= {node.get("feature"), node.get("gate")}
    return [
        f"permission code not in the menu: {code}"
        for code in sorted(set(conf.permissions()) - used - set(exempt))
    ]


def assert_codes_in_menu(exempt=()) -> None:
    _fail(codes_missing_from_menu(exempt), "Permission codes missing from the menu")


# 3. every menu code exists in PERMISSIONS
def menu_codes_missing_from_permissions(exempt_gates=None) -> list[str]:
    """Problems: ``feature`` / ``gate`` codes of the menu that are not keys of ``PERMISSIONS``.

    ``exempt_gates``: codes granted by an outside system, so deliberately not in ``PERMISSIONS``. ``None``
    uses ``NAV["EXTERNAL_CODES"]``; pass a collection to replace it.
    """
    exempt = conf.external_codes() if exempt_gates is None else frozenset(exempt_gates)
    known = set(conf.permissions()) | exempt
    problems = []
    for group in conf.menu() + conf.extra_groups():
        for node in iter_nodes([group]):
            for field in ("feature", "gate"):
                code = node.get(field)
                if code is not None and code not in known:
                    problems.append(f"{field} {code!r} of {node.get('label')!r} is not in PERMISSIONS")
    return problems


def assert_menu_codes_known(exempt_gates=None) -> None:
    _fail(menu_codes_missing_from_permissions(exempt_gates), "Unknown permission codes in the menu")


# 4. every url_name reverses
def unreversible_url_names() -> list[str]:
    """Problems: ``url_name`` of a menu node that does not reverse without arguments."""
    problems = []
    for node, _ in all_pages():
        try:
            reverse(node["url_name"])
        except NoReverseMatch:
            problems.append(f"url_name does not reverse: {node['url_name']}")
    return problems


def assert_urls_reverse() -> None:
    _fail(unreversible_url_names(), "Menu url names that do not reverse")


# 5. every page has brief, desc, keywords
def incomplete_pages() -> list[str]:
    """Problems: page nodes (``MENU``, ``EXTRA_PAGES``) with an empty ``brief``, ``desc`` or ``keywords``."""
    problems = []
    for node, _ in all_pages():
        for field in _PAGE_FIELDS:
            if not node.get(field):
                problems.append(f"{node['url_name']}: empty {field}")
    return problems


def assert_pages_complete() -> None:
    _fail(incomplete_pages(), "Incomplete menu pages")


# 6. keywords are unaccented lowercase
def bad_keywords() -> list[str]:
    """Problems: keywords that are not lowercase ASCII-like text (accents, ``đ`` or capitals)."""
    problems = []
    for node, _ in all_pages():
        for kw in node.get("keywords") or ():
            if not _is_ascii_lower(kw):
                problems.append(f"{node['url_name']}: keyword not unaccented lowercase: {kw!r}")
    return problems


def assert_keywords_normalized() -> None:
    _fail(bad_keywords(), "Bad keywords")


# 7. templates do not hardcode menu links
def hardcoded_menu_links(template_files, allowed_url_names=()) -> list[str]:
    """Problems: ``{% url 'X' %}`` in the given template files where ``X`` is a menu ``url_name``."""
    menu_names = {node["url_name"] for node, _ in menu_pages()} - set(allowed_url_names)
    problems = []
    for path in template_files:
        text = Path(path).read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            for match in _URL_TAG.finditer(line):
                if match.group(2) in menu_names:
                    problems.append(f"{path}:{number}: hardcoded menu link {match.group(2)}")
    return problems


def assert_no_hardcoded_menu_links(template_files, allowed_url_names=()) -> None:
    _fail(hardcoded_menu_links(template_files, allowed_url_names), "Hardcoded menu links")


# 8. every GET page is in the menu
def pages_missing_from_menu(
    urlconf=None, exempt=(), ignore_namespaces=DEFAULT_IGNORE_NAMESPACES, public_only=False, url_prefix=None,
) -> list[str]:
    """Problems: named routes that reverse without arguments (and answer GET) but are in no ``MENU`` or
    ``EXTRA_PAGES`` node. List API, POST-only and redirect routes in ``exempt``.

    Scope: ``public_only=True`` checks only the names in ``PUBLIC_URL_NAMES``; ``url_prefix`` (a string or a
    tuple of strings, namespace included, e.g. ``"portal:"``) checks only names starting with it. Both
    narrow the check together.
    """
    in_menu = {node["url_name"] for node, _ in all_pages()}
    public = conf.public_url_names() if public_only else None
    prefixes = (url_prefix,) if isinstance(url_prefix, str) else tuple(url_prefix or ())
    problems = []
    for name, callback in sorted(_collect_url_names(urlconf, ignore_namespaces).items()):
        if name in in_menu or name in exempt:
            continue
        if public is not None and name not in public:
            continue
        if prefixes and not name.startswith(prefixes):
            continue
        view_class = getattr(callback, "view_class", None)
        if view_class is not None and not hasattr(view_class, "get"):
            continue
        try:
            reverse(name, urlconf=urlconf)
        except NoReverseMatch:
            continue  # needs arguments: a detail or action route, not a menu page
        problems.append(f"page in no MENU/EXTRA_PAGES node (add it or exempt it): {name}")
    return problems


def assert_pages_in_menu(
    urlconf=None, exempt=(), ignore_namespaces=DEFAULT_IGNORE_NAMESPACES, public_only=False, url_prefix=None,
) -> None:
    problems = pages_missing_from_menu(urlconf, exempt, ignore_namespaces, public_only, url_prefix)
    _fail(problems, "Pages missing from the menu")


def assert_nav_consistent(
    *, template_files=(), allowed_url_names=(), exempt_pages=(), exempt_codes=(), urlconf=None,
    ignore_namespaces=DEFAULT_IGNORE_NAMESPACES, exempt_gates=None, public_only=False, url_prefix=None,
) -> None:
    """Run every check above; fails with all problems at once."""
    problems = [
        *unclassified_url_names(urlconf, ignore_namespaces),
        *codes_missing_from_menu(exempt_codes),
        *menu_codes_missing_from_permissions(exempt_gates),
        *unreversible_url_names(),
        *incomplete_pages(),
        *bad_keywords(),
        *hardcoded_menu_links(template_files, allowed_url_names),
        *pages_missing_from_menu(
            urlconf, exempt_pages, ignore_namespaces, public_only, url_prefix),
    ]
    _fail(problems, "Navigation problems")
