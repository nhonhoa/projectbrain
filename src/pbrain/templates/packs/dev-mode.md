---
title: Feature release and dev mode
summary: Wire a Django web project to the hub-features release gate instead of writing one, and keep the gate honest.
when: a web project needs to hide unfinished features, release them in stages (dev, pilot, public), or has a dev mode switch
---
Use the shared package `hub-features` (sub-app `hub_features.releases`), installed from its tag
(`pip install "hub-features @ git+https://github.com/nhonhoa/projectbrain@hub-features-vX.Y.Z#subdirectory=packages/hub-features"`).
Do not write a second gate. Every feature is `dev`, `pilot` or `public`; unreleased ones are hidden from
menus and their URLs are blocked until released.

Wiring (the package README has the exact API):
1. `INSTALLED_APPS += "hub_features.releases"`; `migrate`.
2. `MIDDLEWARE`: `hub_features.releases.middleware.FeatureGateMiddleware` after the session and every
   middleware that signs the user in.
3. Context processor `hub_features.releases.context_processors.feature_flags`.
4. `HUB_FEATURES` setting: `REGISTRY` (required), and as needed `CAN_MANAGE`, `SCOPE`, `HTMX_ERROR`,
   `BASE_TEMPLATE`.
5. A registry module with `FEATURES` and `CORE_URLS`; `include("hub_features.releases.urls")` under any prefix.
6. Templates: `hub_features_css`, `if_feature` / `feature_badge` around menu items and buttons,
   `dev_mode_toggle` before `</body>`.
7. A test calling `assert_all_urls_classified()`.

Rules:
- Dev mode (`?mode=dev`, kept in the session) only lifts the release gate. It grants no permission: a role
  that is refused stays refused. Do not add role shortcuts to the gate.
- A new feature starts as `dev` and every URL name must belong to a feature or to `CORE_URLS`; the
  `assert_all_urls_classified` test is mandatory, so an unclassified URL fails CI instead of going live open.
- Secondary URLs (form popups, review pages, polling endpoints, exports) belong to the same feature as the
  page that uses them, or the page opens and its popup is blocked.
- Turning the middleware on breaks old tests that call dev URLs. Turn dev mode on in `conftest` with the
  `dev_mode_on_login` fixture; never loosen the gate to make them pass.
- The gate hides UI and URLs only. Background jobs, signals and services keep running for hidden features.
- Pilot is judged by the scope of the current request, not by the object being viewed.
- Hide create, edit and delete buttons of a feature that is not released, but keep the page that shows data
  already stored.
- A data migration that seeds rows for an optional app (for example a group mapping for a login app) must
  run when that app is switched off: depend on it conditionally and catch `LookupError` from `apps.get_model`.
- Changing a status needs a note that states the evidence it was checked (test run, manual pass); the
  management page refuses an empty note.
