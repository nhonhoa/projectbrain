from . import services


def feature_flags(request):
    """``dev_mode`` (set by the middleware) and ``can_manage_releases`` for base templates."""
    return {
        "dev_mode": bool(getattr(request, "dev_mode", False)),
        "can_manage_releases": services.can_manage(getattr(request, "user", None)),
    }
