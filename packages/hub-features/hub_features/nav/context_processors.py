from . import services


def nav(request):
    """``hub_nav_menu`` and ``hub_nav_search_entries`` for signed-in users."""
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return {}
    return {
        "hub_nav_menu": services.menu_for(request),
        "hub_nav_search_entries": services.search_entries_for(request),
    }
