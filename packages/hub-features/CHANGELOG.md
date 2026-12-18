# Changelog

## 0.2.0

### Added

- `hub_features.nav` (Django app, label `hub_features_nav`): one menu registry (`HUB_FEATURES["NAV"]`) that
  feeds the navbar menu, a user-guide page and a permission-filtered quick feature search.
  - `services`: `allowed_codes` (project hook, cached on the request), `build_menu`, `build_catalog`,
    `build_search_entries`, and the request helpers `menu_for`, `catalog_for`, `search_entries_for`.
    Hidden parents with visible children stay as non-clickable labels; empty groups are dropped.
  - Optional `NavPermissionMiddleware`: 403 when a mapped URL needs codes the user does not hold.
  - Context processor `nav` (`hub_nav_menu`, `hub_nav_search_entries`), guide view
    (`hub_features_nav:guide`), templates `guide.html`, `search.html`, `navbar.html`, static `search.js`,
    `guide.js`, `nav.css`, template tags `hub_nav_css`, `hub_nav_search`, `hub_nav_navbar`.
  - When `hub_features.releases` is installed, pages whose release feature is not visible are hidden too.
  - Test helpers `hub_features.nav.testing`: `unclassified_url_names`, `codes_missing_from_menu`,
    `menu_codes_missing_from_permissions`, `unreversible_url_names`, `incomplete_pages`, `bad_keywords`,
    `hardcoded_menu_links`, `pages_missing_from_menu`, each with an `assert_*` wrapper, and
    `assert_nav_consistent` that runs them all.
  - Test helper options: `exempt_gates` / `NAV["EXTERNAL_CODES"]` (menu codes granted outside `PERMISSIONS`),
    `public_only` and `url_prefix` for the pages-in-menu check (also on `assert_nav_consistent`).
  - UI texts are translatable (Django i18n) and overridable with `NAV["TEXT"]`; `NAV["GUIDE_URL_NAME"]`
    sets the guide the search footer links to.
  - Middleware: `NAV["FORBIDDEN_MESSAGE"]`, `NAV["FORBIDDEN_VIEW"]` and a `hub_features.nav` warning log on
    each block.

## 0.1.0

### Added

- `hub_features`: a box of shared Django features. The root module only holds `__version__`.
- `hub_features.releases` (Django app, label `hub_features_releases`): release gate for URLs and menus.
  A feature is `dev` (dev mode only), `pilot` (dev mode, or a pilot scope) or `public`.
  - `registry`: `Feature`, `load_registry()` over a project module (`FEATURES`, `CORE_URLS`); a URL name in
    two features is an error.
  - Models `FeatureRelease`, `FeatureReleaseLog`, `FeatureUsageLog`; pilot scopes are plain strings, no
    foreign key to project models.
  - `services`: `feature_for_url`, `feature_status`, `is_visible`, `can_manage`, `set_status`,
    `record_usage`, `usage_summary`, `release_overview`.
  - `FeatureGateMiddleware`: `?mode=dev|normal`, `request.dev_mode`, 404 page or HTMX error for gated URLs.
  - Template tags `if_feature`, `feature_badge`, `dev_mode_toggle`, `hub_features_css`; small stylesheet
    `hub_features/releases.css`.
  - Management page (`hub_features.releases.urls`, name `hub_features_releases:releases`).
  - Context processor `feature_flags`.
  - Test helpers `dev_mode_on_login`, `set_dev_mode`, `unclassified_url_names`, `assert_all_urls_classified`.
