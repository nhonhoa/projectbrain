# hub-features

A box of shared Django features. Each feature is a sub-package that is its own Django app.

| Sub-package | What it does |
|---|---|
| `hub_features.releases` | Release gate: every URL belongs to a feature that is `dev`, `pilot` or `public`. Hides menus and blocks URLs until released; dev mode by URL; management page, change log, usage stats. |

Later features get their own sub-package. The root `hub_features` holds only `__version__`.

## Install

```
pip install "hub-features @ git+https://github.com/nhonhoa/projectbrain@hub-features-v0.1.0#subdirectory=packages/hub-features"
```

## Setup (`hub_features.releases`)

```python
INSTALLED_APPS = [
    # ...
    "django.contrib.staticfiles",
    "hub_features.releases",
]

MIDDLEWARE = [
    # ... SessionMiddleware, AuthenticationMiddleware, and every middleware that signs the user in ...
    "hub_features.releases.middleware.FeatureGateMiddleware",
]

TEMPLATES = [{
    # ...
    "OPTIONS": {"context_processors": [
        # ...
        "django.template.context_processors.request",
        "hub_features.releases.context_processors.feature_flags",  # dev_mode, can_manage_releases
    ]},
}]

# urls.py
path("dev/features/", include("hub_features.releases.urls")),   # any prefix; name hub_features_releases:releases
```

Then `python manage.py migrate`.

### Settings

One dict. Only `REGISTRY` is required.

```python
HUB_FEATURES = {
    "REGISTRY": "myproject.features",          # module with FEATURES and CORE_URLS
    "CAN_MANAGE": "myproject.perms.can_release",  # callable(user) -> bool; default: user.is_superuser
    "SCOPE": {                                  # optional: pilot by scope (store, tenant, team, ...)
        "current": "myproject.scope.current",   # callable(request) -> str | None
        "choices": "myproject.scope.choices",   # callable() -> [(key, label), ...]
    },
    "HTMX_ERROR": "myproject.htmx.popup_error",  # callable(request, message) -> HttpResponse
    "BASE_TEMPLATE": "base.html",               # the manage and gated pages extend it
    "CONTENT_BLOCK": "content",                 # block of BASE_TEMPLATE that holds the page body
    "SESSION_KEY": "hub_features_dev_mode",
    "QUERY_PARAM": "mode",                      # ?mode=dev / ?mode=normal
    "USAGE_LOG": True,                          # count uses of non-public features
}
```

| Key | Default | Meaning |
|---|---|---|
| `REGISTRY` | required | Dotted path of the registry module. |
| `CAN_MANAGE` | superuser | Who may open the management page and change status. |
| `SCOPE` | none | Without it, `pilot` is visible in dev mode only, the scope picker is hidden and `set_status(..., "pilot", [])` is accepted. With it, `pilot` needs at least one scope. |
| `HTMX_ERROR` | plain 200 HTML fragment | Answer for a gated HTMX request (header `HX-Request: true`). |
| `BASE_TEMPLATE`, `CONTENT_BLOCK` | `base.html`, `content` | Where the manage and gated pages render. |
| `SESSION_KEY`, `QUERY_PARAM` | `hub_features_dev_mode`, `mode` | Dev mode switch. |
| `USAGE_LOG` | `True` | Write `FeatureUsageLog` for dev and pilot features. |

### Registry

```python
# myproject/features.py
from hub_features.releases.registry import Feature

FEATURES = [                     # list of Feature, or dict key -> Feature
    Feature("orders", "Orders", ("order_list", "order_detail", "order_popup"), "public"),
    Feature("reports_v2", "Reports v2", ("report_v2", "report_v2_export")),   # default_status "dev"
]
CORE_URLS = {"login", "logout", "profile"}   # always open; gating them would lock users out
```

- Every URL name must be in exactly one feature or in `CORE_URLS`. A name in two features, or in a feature
  and in core, raises `ImproperlyConfigured` when the registry loads.
- Namespaced URLs are written with the namespace: `"billing:invoice_list"`.
- The management page (`hub_features_releases:releases`) is added to core automatically.
- The registry is cached per module path; `registry.clear_cache()` in tests that swap it.
- Default status is `dev`, so a new feature is hidden until someone releases it. Overrides live in the
  database and are changed on the management page (a note is required and the change is logged).

### Menus and templates

```django
{% load hub_features %}
{% hub_features_css %}                      {# in <head>: badges and the floating button #}

{% if_feature "reports_v2" %}
  <a href="{% url 'report_v2' %}">Reports {% feature_badge "reports_v2" %}</a>
{% endif_feature %}

{% dev_mode_toggle %}                       {# before </body>; renders only in dev mode #}
{% if can_manage_releases %}<a href="{% url 'hub_features_releases:releases' %}">Releases</a>{% endif %}
```

`feature_badge` prints a `DEV` / `PILOT` pill (only in dev mode). Classes: `hub-feat-badge`,
`hub-feat-badge--dev|--pilot`, `hub-feat-toggle`, `hub-feat-error`; they do not depend on any project CSS.
Override the templates `hub_features/releases/{manage,gated,dev_toggle}.html` in your project to restyle.
`manage.html` and `gated.html` are page bodies (no `{% extends %}`): the package wraps them in
`BASE_TEMPLATE` / `CONTENT_BLOCK`.

### Test helpers

```python
# conftest.py
from hub_features.releases.testing import dev_mode_on_login  # noqa: F401  (fixture)

@pytest.fixture(autouse=True)
def _dev(dev_mode_on_login): ...      # every force_login/login also turns dev mode on

# test_urls.py
from hub_features.releases.testing import assert_all_urls_classified, set_dev_mode, unclassified_url_names

def test_every_url_is_classified():
    assert_all_urls_classified()      # or unclassified_url_names(urlconf=None, ignore_namespaces=("admin",))

set_dev_mode(client, True)            # for a logged-in test client
```

## Notes

- Dev mode grants no permission. It only lifts the release gate; views still check roles as before.
- A feature's secondary URLs (form popups, partials, exports, print views) must be in the same feature as
  the page that uses them, or the page opens and its popup is blocked.
- Pilot is judged by the scope of the current request (`SCOPE["current"]`), not by the object being viewed.
- The gate hides UI and URLs only. It does not stop background jobs, signals or API clients that do not go
  through these URL names.
- Anonymous requests pass the gate (the view's own login check applies); `?mode=` is ignored for them.
- Usage logging failures are logged and never block a request.
- Registry URL names are matched against `request.resolver_match.view_name` (namespace included).

## Tests

```
pip install -e ".[test]"
python -m pytest -q
python -m ruff check .
```
