"""Tags: hub_nav_css, hub_nav_search, hub_nav_navbar."""

from django import template
from django.templatetags.static import static
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html

from hub_features.nav import conf, services

register = template.Library()


def _entries(context):
    if "hub_nav_search_entries" in context:
        return context["hub_nav_search_entries"]
    request = context.get("request")
    if request is None or not request.user.is_authenticated:
        return []
    return services.search_entries_for(request)


@register.simple_tag
def hub_nav_css():
    """``<link>`` to the small stylesheet of the search box, the guide page and the navbar labels."""
    return format_html('<link rel="stylesheet" href="{}">', static("hub_features/nav/nav.css"))


@register.inclusion_tag("hub_features/nav/search.html", takes_context=True)
def hub_nav_search(context, placeholder=None):
    """Quick feature search box (input, results, entries as JSON, script). Renders nothing for anonymous."""
    entries = _entries(context)
    try:
        guide_url = reverse(conf.get("GUIDE_URL_NAME"))
    except NoReverseMatch:
        guide_url = ""
    return {
        "entries": entries, "show": bool(entries), "guide_url": guide_url,
        "placeholder": placeholder or conf.text("search_placeholder"),
        "empty_text": conf.text("search_empty"), "guide_text": conf.text("search_guide_link"),
    }


@register.inclusion_tag("hub_features/nav/navbar.html", takes_context=True)
def hub_nav_navbar(context):
    """Bootstrap 5 navbar items from ``hub_nav_menu`` (projects may render the menu themselves)."""
    request = context.get("request")
    menu = context.get("hub_nav_menu")
    if menu is None and request is not None and request.user.is_authenticated:
        menu = services.menu_for(request)
    return {"menu": menu or []}
