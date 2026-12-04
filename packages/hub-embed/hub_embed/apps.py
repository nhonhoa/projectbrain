"""Django app configuration for hub_embed."""

from django.apps import AppConfig


class HubEmbedConfig(AppConfig):
    """App config; registers the system checks on startup."""

    name = "hub_embed"
    verbose_name = "Hub embed"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        """Import the checks module so its ``@register`` decorators run."""
        from hub_embed import checks  # noqa: F401
