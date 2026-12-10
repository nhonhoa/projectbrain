"""Release logic (plain Python + ORM; testable without HTTP). Catalogue: ``registry``."""

from __future__ import annotations

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max, Q, Sum
from django.utils import timezone

from . import conf
from .models import FeatureRelease, FeatureReleaseLog, FeatureUsageLog
from .registry import PILOT, PUBLIC, STATUSES, load_registry


def feature_for_url(url_name):
    """Feature key owning ``url_name``; None for core, unnamed or unclassified URLs."""
    return load_registry().url_to_feature.get(url_name) if url_name else None


# ---------- scope (optional) ----------
def scope_choices() -> list[tuple[str, str]]:
    """``[(key, label)]`` of pilot scopes; empty when ``SCOPE`` is not configured."""
    scope = conf.scope_config()
    if scope is None:
        return []
    return [(str(k), str(v)) for k, v in conf.load_callable(scope["choices"])()]


def current_scope(request):
    """Scope key of the request (cached on it); None without ``SCOPE`` or when none is selected."""
    if hasattr(request, "_hub_features_scope"):
        return request._hub_features_scope
    scope = conf.scope_config()
    value = conf.load_callable(scope["current"])(request) if scope else None
    request._hub_features_scope = None if value in (None, "") else str(value)
    return request._hub_features_scope


# ---------- state ----------
def _state(key, cache=None):
    """(status, frozenset(pilot_scopes)); ``cache`` is a dict shared within one request."""
    if cache is not None:
        if "_all" not in cache:
            cache["_all"] = {
                r.key: (r.status, frozenset(r.pilot_scopes or [])) for r in FeatureRelease.objects.all()
            }
        overrides = cache["_all"]
    else:
        row = FeatureRelease.objects.filter(key=key).first()
        overrides = {key: (row.status, frozenset(row.pilot_scopes or []))} if row else {}
    if key in overrides:
        return overrides[key]
    feature = load_registry().features.get(key)
    return (feature.default_status if feature else PUBLIC, frozenset())


def feature_status(key, cache=None):
    return _state(key, cache)[0]


def is_visible(user, scope_key, key, dev_mode, cache=None) -> bool:
    """public: everyone; pilot: dev mode or the current scope is a pilot scope; dev: dev mode only."""
    status, pilot = _state(key, cache)
    if status == PUBLIC or dev_mode:
        return True
    return status == PILOT and bool(scope_key) and scope_key in pilot


def can_manage(user) -> bool:
    if not (user and user.is_authenticated):
        return False
    setting = conf.get("CAN_MANAGE")
    if setting:
        return bool(conf.load_callable(setting)(user))
    return bool(user.is_superuser)


@transaction.atomic
def set_status(key, status, pilot_scopes, note, by):
    """Change a feature's status. Note is required; pilot needs >= 1 scope when ``SCOPE`` is configured."""
    if key not in load_registry().features:
        raise ValidationError("Tính năng không tồn tại.")
    if status not in STATUSES:
        raise ValidationError("Trạng thái không hợp lệ.")
    note = (note or "").strip()
    if not note:
        raise ValidationError("Phải ghi chú lý do đổi trạng thái.")
    scopes = sorted({str(s) for s in (pilot_scopes or [])}) if status == PILOT else []
    choices = dict(scope_choices())
    if scopes and choices:
        unknown = [s for s in scopes if s not in choices]
        if unknown:
            raise ValidationError(f"Phạm vi không hợp lệ: {', '.join(unknown)}.")
    if status == PILOT and choices and not scopes:
        raise ValidationError("Trạng thái pilot cần chọn ít nhất một phạm vi.")
    old_status = _state(key)[0]
    row, _ = FeatureRelease.objects.get_or_create(key=key, defaults={"status": status})
    row.status = status
    row.pilot_scopes = scopes
    row.updated_by = by
    row.save()
    return FeatureReleaseLog.objects.create(
        key=key, old_status=old_status, new_status=status, pilot_scopes=scopes, note=note, changed_by=by
    )


# ---------- usage ----------
def record_usage(user, scope_key, key, url_name):
    """Upsert one use per day (race-safe: get_or_create + F())."""
    now = timezone.now()
    lookup = {"user": user, "scope_key": scope_key or "", "feature_key": key, "date": timezone.localdate(now)}
    defaults = {"url_name": url_name, "count": 0, "first_at": now, "last_at": now}
    try:
        with transaction.atomic():
            obj, _ = FeatureUsageLog.objects.get_or_create(**lookup, defaults=defaults)
    except IntegrityError:
        obj = FeatureUsageLog.objects.get(**lookup)
    FeatureUsageLog.objects.filter(pk=obj.pk).update(count=F("count") + 1, last_at=now, url_name=url_name)


def usage_summary(days=30) -> dict:
    """``{key: {"count", "users", "scopes", "last"}}`` for the last ``days`` days."""
    since = timezone.localdate() - timedelta(days=days)
    rows = (
        FeatureUsageLog.objects.filter(date__gte=since)
        .values("feature_key")
        .annotate(
            count=Sum("count"),
            users=Count("user", distinct=True),
            scopes=Count("scope_key", distinct=True, filter=~Q(scope_key="")),
            last=Max("last_at"),
        )
    )
    return {
        r["feature_key"]: {"count": r["count"], "users": r["users"], "scopes": r["scopes"], "last": r["last"]}
        for r in rows
    }


def release_overview():
    """Rows for the management table: effective status, overridden?, pilot scopes (key, label), usage."""
    overrides = {r.key: r for r in FeatureRelease.objects.all()}
    labels = dict(scope_choices())
    usage = usage_summary()
    rows = []
    for f in load_registry().features.values():
        o = overrides.get(f.key)
        scopes = list(o.pilot_scopes or []) if o else []
        rows.append({
            "feature": f,
            "status": o.status if o else f.default_status,
            "overridden": o is not None,
            "pilot_scopes": scopes,
            "pilot_scope_labels": [labels.get(s, s) for s in scopes],
            "usage": usage.get(f.key, {"count": 0, "users": 0, "scopes": 0}),
        })
    return rows
