"""User-guide page built from the menu registry."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.template import engines
from django.utils.translation import ngettext

from . import conf, services

BODY_TEMPLATE = "hub_features/nav/guide.html"


def render_in_base(request, body_template, context) -> HttpResponse:
    """Render ``body_template`` inside ``BASE_TEMPLATE``'s ``CONTENT_BLOCK``."""
    source = (
        "{% extends hub_nav_base %}"
        "{% block " + conf.get("CONTENT_BLOCK") + " %}{% include hub_nav_body %}{% endblock %}"
    )
    template = engines["django"].from_string(source)
    ctx = {**context, "hub_nav_base": conf.get("BASE_TEMPLATE"), "hub_nav_body": body_template}
    return HttpResponse(template.render(ctx, request))


@login_required
def guide(request):
    groups = services.catalog_for(request)
    for group in groups:
        for item in group["items"]:
            item["permalink_label"] = conf.text("guide_permalink", label=item["label"])
    count = sum(len(g["items"]) for g in groups)
    if conf.get("TEXT") and (conf.get("TEXT") or {}).get("guide_count"):
        count_text = conf.text("guide_count", count=count)
    else:
        count_text = ngettext("%(count)s feature available to you.", "%(count)s features available to you.",
                              count) % {"count": count}
    return render_in_base(request, BODY_TEMPLATE, {
        "groups": groups,
        "item_count": count,
        "text": {
            "title": conf.text("guide_title"),
            "count": count_text,
            "filter": conf.text("guide_filter"),
            "empty": conf.text("guide_empty"),
        },
    })
