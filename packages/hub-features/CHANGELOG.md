# Changelog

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
