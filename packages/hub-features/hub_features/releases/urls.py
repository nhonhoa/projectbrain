from django.urls import path

from . import views

app_name = "hub_features_releases"

urlpatterns = [
    path("", views.releases, name="releases"),
]
