# hub-features

A box of shared Django features. Each feature is a sub-package that is its own Django app.

| Sub-package | What it does |
|---|---|
| `hub_features.releases` | Release gate: every URL belongs to a feature that is `dev`, `pilot` or `public`. Hides menus and blocks URLs until released; dev mode by URL; management page, change log, usage stats. |
| `hub_features.nav` | One menu registry for the navbar menu, a user-guide page and a permission-filtered quick feature search; optional permission middleware and consistency test helpers. |

Later features get their own sub-package. The root `hub_features` holds only `__version__`.

## Install

```
pip install "hub-features @ git+https://github.com/nhonhoa/projectbrain@hub-features-v0.2.0#subdirectory=packages/hub-features"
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

## Setup (`hub_features.nav`)

```python
INSTALLED_APPS = [
    # ...
    "django.contrib.staticfiles",
    "hub_features.nav",
]

MIDDLEWARE = [
    # ... AuthenticationMiddleware, and every middleware that signs the user in ...
    "hub_features.nav.middleware.NavPermissionMiddleware",   # optional: 403 for pages the user has no code for
]

TEMPLATES = [{
    # ...
    "OPTIONS": {"context_processors": [
        # ...
        "django.template.context_processors.request",
        "hub_features.nav.context_processors.nav",  # hub_nav_menu, hub_nav_search_entries
    ]},
}]

# urls.py
path("guide/", include("hub_features.nav.urls")),   # any prefix; name hub_features_nav:guide
```

No models, no migrations.

### Settings

A `NAV` sub-dict of `HUB_FEATURES`. Every value may be the object itself or a dotted path to it.

```python
HUB_FEATURES = {
    # ... releases settings ...
    "NAV": {
        "MENU": "myproject.menu.MENU",                      # tuple of group nodes
        "EXTRA_PAGES": "myproject.menu.EXTRA_PAGES",        # optional group: in guide + search, not in the navbar
        "ALLOWED_CODES": "myproject.perms.allowed_codes",   # callable(request) -> set[str]
        "PERMISSIONS": "myproject.perms.PERMISSIONS",       # optional: code -> url names (middleware, tests)
        "PUBLIC_URL_NAMES": "myproject.perms.PUBLIC_URL_NAMES",  # optional: routes with no permission code
        "BASE_TEMPLATE": "base.html",                       # guide page extends it
        "CONTENT_BLOCK": "content",
    },
}
```

| Key | Default | Meaning |
|---|---|---|
| `MENU` | `()` | Group nodes (see below). |
| `EXTRA_PAGES` | none | One group node (or a tuple of them) listed in the guide and the search only. |
| `ALLOWED_CODES` | required | Project hook. Returns the permission codes of `request.user`. The package owns no permission model; superuser handling and deny-by-default (no codes for an unknown user) are the hook's job. The result is cached on the request. |
| `PERMISSIONS` | none | `{code: {"url_names": [...], ...}}` or `{code: [url_names]}` (both forms may be mixed). Used by the middleware and the test helpers. |
| `PUBLIC_URL_NAMES` | `()` | URL names that need no code. |
| `BASE_TEMPLATE`, `CONTENT_BLOCK` | `HUB_FEATURES["BASE_TEMPLATE"]` / `["CONTENT_BLOCK"]`, then `base.html` / `content` | Where the guide page renders. |
| `EXTERNAL_CODES` | `()` | Codes granted by an outside system: menu nodes may use them as `feature` / `gate` without a `PERMISSIONS` entry. Default for `exempt_gates` in the test helpers. |
| `GUIDE_URL_NAME` | `"hub_features_nav:guide"` | URL name the search footer links to (a project may keep its own guide page). Unknown name: no footer link. |
| `TEXT` | none | Dict overriding UI strings (keys below). Without it the strings are English and translatable with Django i18n (`gettext_lazy`, `{% translate %}`), so a project with locale files needs no override. |
| `FORBIDDEN_MESSAGE` | none | Body of the middleware 403 (default: `TEXT["forbidden"]`). |
| `FORBIDDEN_VIEW` | none | `callable(request, url_name, codes) -> HttpResponse` (or dotted path) that replaces the 403 response; `codes` is the sorted tuple of codes the URL needs. Wins over `FORBIDDEN_MESSAGE`. |

`TEXT` keys (defaults in English): `search_placeholder` ("Search features (Ctrl+K)", also the default of
`{% hub_nav_search "..." %}`), `search_empty` ("No matching feature."), `search_guide_link` ("Open the
user guide"), `guide_title` ("User guide"), `guide_count` (a string using `{count}`; default is the
pluralized "N features available to you."), `guide_filter` ("Filter the guide", placeholder and aria-label),
`guide_empty` ("No feature matches your filter."), `guide_permalink` ("Link to {label}", uses `{label}`),
`forbidden` ("You do not have permission to open this page."). Example:
`"TEXT": {"search_placeholder": "Tìm chức năng (Ctrl+K)", "guide_title": "Hướng dẫn sử dụng"}`.

### Registry

```python
# myproject/menu.py
MENU = (
    {"label": "Sales", "icon": "bi bi-cart", "children": (
        {
            "label": "Orders", "menu_label": "Order list", "icon": "bi bi-receipt",
            "url_name": "order_list",
            "feature": "orders.view",         # permission code; None = any signed-in user
            "gate": "orders.print",           # optional: ALSO required (not instead of "feature")
            "brief": "List and search customer orders.",                   # one sentence: search result
            "desc": "Open an order, follow its status and print the invoice.",  # 2-4 sentences: guide page
            "keywords": ("order", "purchase", "invoice"),                  # unaccented lowercase synonyms
            "divider": False,                 # optional: separator before it in the navbar
            "children": ({...},),             # optional, any depth
        },
    )},
)
EXTRA_PAGES = {"label": "Account", "icon": "bi bi-person", "children": ({...},)}
```

- `icon` is a CSS class string (for example Bootstrap Icons); it is rendered as `<i class="...">`.
- A node is shown when `feature` is `None` or allowed, and `gate` is `None` or allowed. Children are judged
  first: a hidden node with a surviving child stays in the menu as a non-clickable label (`url=""`);
  otherwise it is dropped. A group with no surviving child is dropped.
- The guide lists children even when their parent is hidden, flat per group, with `path` such as
  `Sales › Orders`.
- With `hub_features.releases` installed, a node whose URL belongs to a release feature that is not visible
  to the request (dev / pilot gate) is hidden as well.

### Menu, search and guide in templates

```django
{% load hub_nav %}
{% hub_nav_css %}                       {# in <head> #}
<ul class="navbar-nav">{% hub_nav_navbar %}</ul>   {# optional Bootstrap 5 dropdowns from hub_nav_menu #}
{% hub_nav_search %}                    {# search box: Ctrl/Cmd+K, arrows, Enter, Esc; footer links to the guide #}
```

- `hub_nav_menu` (context) is `[{label, menu_label, icon, url, url_name, divider, children}]`: render it
  yourself if the project has its own navbar. `url == ""` means a label without link.
- `hub_nav_search_entries` is `[{label, url, brief, path, keywords}]`; `{% hub_nav_search %}` writes it with
  `json_script`. Search is client side (`hub_features/nav/search.js`): accent-insensitive, every word must
  match label, brief, path or keywords; label matches rank first; top 8. All text is inserted as text,
  never as HTML.
- The guide page (`hub_features_nav:guide`, template `hub_features/nav/guide.html`, a page body like the
  releases templates) lists the allowed pages with a filter box. Each entry has `id="<url name slug>"`
  (`order_list` -> `#order-list`, `billing:invoice` -> `#billing-invoice`) for deep links. Override the
  templates in your project to restyle.

### Middleware

`NavPermissionMiddleware` returns 403 when the resolved URL name (namespace included) appears in
`PERMISSIONS` and the user holds none of those codes. Routes in `PUBLIC_URL_NAMES`, routes in no
`PERMISSIONS` entry and anonymous requests pass (login is handled elsewhere). To refuse unlisted routes,
keep them out of the project (the test helpers below fail on them) or deny in the `ALLOWED_CODES` hook.
Each block is logged as a warning on the `hub_features.nav` logger (user, url name, required codes).

### Test helpers

```python
# test_nav.py
from hub_features.nav.testing import assert_nav_consistent

def test_nav():
    assert_nav_consistent(
        template_files=["templates/base.html"],     # no {% url 'x' %} for a menu page (hardcoded menu)
        allowed_url_names={"order_list"},           # ... except these
        exempt_pages={"home", "api_orders"},        # named routes that are deliberately not menu pages
        exempt_codes={"superuser"},                 # codes that are deliberately not in the menu
        exempt_gates={"crm.sync"},                  # menu codes granted outside PERMISSIONS (default NAV["EXTERNAL_CODES"])
        public_only=True,                           # pages check: only names in PUBLIC_URL_NAMES
        url_prefix=("portal:",),                    # pages check: only names starting with these
    )
```

Each check also stands alone and returns a list of problem strings; `assert_*` raises with all of them:

| Check | `assert_*` | Finds |
|---|---|---|
| `unclassified_url_names(urlconf=None, ignore_namespaces=("admin", "hub_features_nav"))` | `assert_all_urls_classified` | named route in neither `PERMISSIONS` nor `PUBLIC_URL_NAMES` |
| `codes_missing_from_menu(exempt=())` | `assert_codes_in_menu` | code of `PERMISSIONS` used by no `feature` / `gate` |
| `menu_codes_missing_from_permissions(exempt_gates=None)` | `assert_menu_codes_known` | `feature` / `gate` that is not in `PERMISSIONS` and not in `exempt_gates` (`None` = `NAV["EXTERNAL_CODES"]`; a collection replaces it) |
| `unreversible_url_names()` | `assert_urls_reverse` | `url_name` that does not reverse |
| `incomplete_pages()` | `assert_pages_complete` | empty `brief`, `desc` or `keywords` |
| `bad_keywords()` | `assert_keywords_normalized` | keyword with accents or capitals |
| `hardcoded_menu_links(template_files, allowed_url_names=())` | `assert_no_hardcoded_menu_links` | `{% url %}` of a menu page in a template |
| `pages_missing_from_menu(urlconf=None, exempt=(), ignore_namespaces=..., public_only=False, url_prefix=None)` | `assert_pages_in_menu` | named route that reverses without arguments and answers GET but is in no node; `public_only` limits the check to `PUBLIC_URL_NAMES`, `url_prefix` (str or tuple, namespace included) to names starting with it |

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
