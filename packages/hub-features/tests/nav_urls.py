from django.http import HttpResponse
from django.urls import include, path


def _ok(request):
    return HttpResponse("ok")


nav_pages = [
    path("n/orders/", _ok, name="nav_orders"),
    path("n/exports/", _ok, name="nav_exports"),
    path("n/labels/", _ok, name="nav_labels"),
    path("n/customers/", _ok, name="nav_customers"),
    path("n/inventory/", _ok, name="nav_inventory"),
    path("n/beta/", _ok, name="nav_beta"),
    path("n/settings/", _ok, name="nav_settings"),
    path("n/profile/", _ok, name="nav_profile"),
]
guide = path("guide/", include("hub_features.nav.urls"))

urlpatterns = [*nav_pages, guide]
