"""Tags: if_feature, feature_badge, dev_mode_toggle, hub_features_css."""

from django import template
from django.templatetags.static import static
from django.utils.html import format_html

from hub_features.releases import conf, services
from hub_features.releases.middleware import feature_cache
from hub_features.releases.registry import DEV, PILOT

register = template.Library()


def _visible(context, key) -> bool:
    request = context.get("request")
    if request is None or not request.user.is_authenticated:
        return False
    return services.is_visible(
        request.user, services.current_scope(request), key,
        getattr(request, "dev_mode", False), feature_cache(request),
    )


class _IfFeatureNode(template.Node):
    def __init__(self, key, nodelist):
        self.key, self.nodelist = key, nodelist

    def render(self, context):
        return self.nodelist.render(context) if _visible(context, self.key.resolve(context)) else ""


@register.tag
def if_feature(parser, token):
    bits = token.split_contents()
    if len(bits) != 2:
        raise template.TemplateSyntaxError('{% if_feature "key" %}')
    nodelist = parser.parse(("endif_feature",))
    parser.delete_first_token()
    return _IfFeatureNode(parser.compile_filter(bits[1]), nodelist)


@register.simple_tag(takes_context=True)
def feature_badge(context, key):
    """DEV / PILOT pill; only in dev mode and while the feature is not public."""
    request = context.get("request")
    if request is None or not getattr(request, "dev_mode", False):
        return ""
    status = services.feature_status(key, feature_cache(request))
    if status == DEV:
        return format_html('<span class="hub-feat-badge hub-feat-badge--{}">{}</span>', "dev", "DEV")
    if status == PILOT:
        return format_html('<span class="hub-feat-badge hub-feat-badge--{}">{}</span>', "pilot", "PILOT")
    return ""


@register.inclusion_tag("hub_features/releases/dev_toggle.html", takes_context=True)
def dev_mode_toggle(context):
    """Floating button back to normal mode; renders nothing outside dev mode."""
    request = context.get("request")
    return {
        "show": bool(request is not None and getattr(request, "dev_mode", False)),
        "param": conf.get("QUERY_PARAM"),
    }


@register.simple_tag
def hub_features_css():
    """``<link>`` to the small stylesheet of badges and the floating button."""
    return format_html('<link rel="stylesheet" href="{}">', static("hub_features/releases.css"))
