from django.http import HttpResponse
from django.urls import path

from tests.urls import urlpatterns as base

urlpatterns = base + [path("x/", lambda r: HttpResponse("x"), name="unlisted_page")]
