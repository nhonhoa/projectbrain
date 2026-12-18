from django.http import HttpResponse
from django.shortcuts import render
from django.urls import include, path

from tests.nav_urls import guide, nav_pages


def _ok(request):
    return HttpResponse("ok")


def nav_page(request):
    return render(request, "nav_page.html")


def menu(request):
    return render(request, "menu.html")


urlpatterns = [
    path("public/", _ok, name="public_page"),
    path("dev/", _ok, name="dev_page"),
    path("dev-popup/", _ok, name="dev_popup"),
    path("pilot/", _ok, name="pilot_page"),
    path("core/", _ok, name="core_page"),
    path("login/", _ok, name="login"),
    path("menu/", menu, name="menu_page"),
    path("unnamed/", _ok),
    path("releases/", include("hub_features.releases.urls")),
    path("nav-page/", nav_page, name="nav_page"),
    *nav_pages,
    guide,
]
