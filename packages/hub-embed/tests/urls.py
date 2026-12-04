from django.http import HttpResponse
from django.urls import path
from django.views import View

from hub_embed.views import EmbedViewMixin


class DemoView(EmbedViewMixin, View):
    allowed_modes = ("demo",)

    def get(self, request, token):
        if request.GET.get("boom"):
            raise RuntimeError("boom")
        return HttpResponse(f"user={self.embed_user.username if self.embed_user else 'none'}")

    def post(self, request, token):
        if request.POST.get("boom"):
            raise RuntimeError("boom")
        if request.POST.get("deny"):
            from django.core.exceptions import PermissionDenied

            raise PermissionDenied("nope")
        return HttpResponse("ok")


urlpatterns = [path("embed/<str:token>/", DemoView.as_view(), name="demo-embed")]
