from django.http import HttpResponse
from django.urls import path
from django.views import View

from tests.nav_urls import urlpatterns as base


class PostOnly(View):
    http_method_names = ["post"]

    def post(self, request):
        return HttpResponse("ok")


def _ok(request):
    return HttpResponse("ok")


urlpatterns = base + [
    path("n/<int:pk>/", _ok, name="nav_detail"),
    path("n/post-only/", PostOnly.as_view(), name="nav_post_only"),
    path("n/new/", _ok, name="nav_new"),
]
