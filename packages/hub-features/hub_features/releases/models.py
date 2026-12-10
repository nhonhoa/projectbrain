"""Release state overrides, change log and usage stats."""

from django.conf import settings
from django.db import models


class FeatureRelease(models.Model):
    """Override of a feature's default status. ``pilot_scopes``: scope keys (strings) allowed in pilot."""

    key = models.CharField("Tính năng", max_length=60, unique=True)
    status = models.CharField("Trạng thái", max_length=10)
    pilot_scopes = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "Phát hành tính năng"
        verbose_name_plural = "Phát hành tính năng"

    def __str__(self):
        return f"{self.key}: {self.status}"


class FeatureReleaseLog(models.Model):
    key = models.CharField(max_length=60, db_index=True)
    old_status = models.CharField(max_length=10)
    new_status = models.CharField(max_length=10)
    pilot_scopes = models.JSONField(default=list, blank=True)
    note = models.TextField("Ghi chú")
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-changed_at", "-id"]


class FeatureUsageLog(models.Model):
    """Uses of a non-public feature, merged per (user, scope, feature, day). Empty scope_key = none."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    scope_key = models.CharField(max_length=100, blank=True, default="")
    feature_key = models.CharField(max_length=60)
    url_name = models.CharField(max_length=120)
    date = models.DateField()
    count = models.PositiveIntegerField(default=0)
    first_at = models.DateTimeField()
    last_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "scope_key", "feature_key", "date"], name="hub_features_usage_day"
            ),
        ]
        indexes = [models.Index(fields=["feature_key", "date"])]
