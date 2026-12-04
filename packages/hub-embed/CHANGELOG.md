# Changelog

## 0.1.0

First release: the generic part of "embed an iframe for another app, with the caller's SSO identity".

Added
- `hub_embed.tokens`: `issue_launch_token` / `read_launch_token`, opaque signed token (random session id),
  payload kept in the cache, mode-restricted, `LaunchTokenInvalid` (a `BadSignature`).
- `hub_embed.errors`: `EmbedLaunchError`, `SsoIdentityError`, error code constants.
- `hub_embed.identity`: `read_sso_token` (token never in the query string), `resolve_embed_user`, pluggable
  verifier (`HUB_EMBED_SSO_VERIFIER`) with a 60 s cache keyed by sha256 of the token.
- `hub_embed.contrib.your_sso_sdk`: verifier for the `your_sso_sdk` SDK (lazy import, optional).
- `hub_embed.views`: `EmbedViewMixin` (xframe exempt, embeddable 404/403/500 page, user re-fetch) and
  `issue_launch_url`.
- `embed-host.js` / `embed-frame.js`: parent-side mount with origin-checked refresh/resize messages, and
  the frame-side resize observer and refresh button.
- System checks `hub_embed.W001` (LocMemCache without DEBUG) and `hub_embed.W002` (cookie SameSite/Secure).
