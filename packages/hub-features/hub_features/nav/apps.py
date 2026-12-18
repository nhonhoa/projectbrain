"""Django app configuration for hub_features.nav."""

from django.apps import AppConfig


class NavConfig(AppConfig):
    name = "hub_features.nav"
    label = "hub_features_nav"
    verbose_name = "Navigation"
    default_auto_field = "django.db.models.BigAutoField"
