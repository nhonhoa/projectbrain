from django import template
from django.utils.html import format_html

from hub_ui.formatting import NUMBER_LOCALES, default_locale, format_number, format_number_vn, format_vnd

register = template.Library()

# `{{ value|format_vnd }}` -> 1.000.000
register.filter("format_vnd", format_vnd)


@register.filter
def vn_number(value, decimal_places=0):
    """Vietnamese number format, e.g. 1.234,56."""
    return format_number_vn(value, decimal_places=_places(decimal_places))


def _places(decimal_places):
    try:
        return int(decimal_places)
    except (TypeError, ValueError):
        return 0


@register.filter
def hub_number(value, decimal_places=0):
    """Number in the project's declared locale (``HUB_NUMBER_LOCALE``), plain ``1234.50`` without one.

    Use it to prefill ``data-hub-number`` inputs: ``value="{{ qty|hub_number:3 }}"``.
    """
    return format_number(value, decimal_places=_places(decimal_places))


@register.simple_tag
def hub_locale_attr():
    """``data-hub-locale="..."`` for ``<html>`` (how hub-ui.js learns the locale); empty if undeclared."""
    name = default_locale()
    if name is None:
        return ""
    if name not in NUMBER_LOCALES:
        raise LookupError(f"HUB_NUMBER_LOCALE: unknown number locale {name!r}")
    return format_html('data-hub-locale="{}"', name)


@register.simple_tag(takes_context=True)
def query_replace(context, param, value):
    """Current query string with ``param`` set to ``value`` (other filters kept).

    For pagination links: ``?{% query_replace "page" 2 %}``.
    """
    query = context["request"].GET.copy()
    query[param] = value
    return query.urlencode()
