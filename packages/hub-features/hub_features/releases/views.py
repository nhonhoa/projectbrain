"""Management page for release states."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import HttpResponseForbidden
from django.shortcuts import redirect

from . import conf, services
from .middleware import render_in_base
from .models import FeatureReleaseLog
from .registry import STATUS_LABELS, STATUSES, load_registry


@login_required
def releases(request):
    if not services.can_manage(request.user):
        return HttpResponseForbidden("Bạn không có quyền quản lý phát hành tính năng.")
    features = load_registry().features
    if request.method == "POST":
        key = request.POST.get("key", "")
        try:
            services.set_status(
                key, request.POST.get("status", ""), request.POST.getlist("pilot_scopes"),
                request.POST.get("note", ""), request.user,
            )
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages), fail_silently=True)
        else:
            messages.success(request, f"Đã cập nhật \"{features[key].label}\".", fail_silently=True)
        return redirect("hub_features_releases:releases")
    choices = services.scope_choices()
    labels = dict(choices)
    logs = list(FeatureReleaseLog.objects.select_related("changed_by")[:30])
    for log in logs:
        log.scope_labels = [labels.get(s, s) for s in log.pilot_scopes or []]
    return render_in_base(request, "hub_features/releases/manage.html", {
        "rows": services.release_overview(),
        "logs": logs,
        "scope_choices": choices,
        "has_scope": bool(choices),
        "query_param": conf.get("QUERY_PARAM"),
        "statuses": [(s, STATUS_LABELS[s]) for s in STATUSES],
        "status_labels": STATUS_LABELS,
    })
