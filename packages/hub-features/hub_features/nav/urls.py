from django.urls import path

from . import views

app_name = "hub_features_nav"

urlpatterns = [
    path("", views.guide, name="guide"),
]
