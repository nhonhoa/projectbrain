"""Django app configuration for hub_features.releases."""

from django.apps import AppConfig


class ReleasesConfig(AppConfig):
    name = "hub_features.releases"
    label = "hub_features_releases"
    verbose_name = "Phát hành tính năng"
    default_auto_field = "django.db.models.BigAutoField"
