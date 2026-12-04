# Changelog

## 0.2.0

Added
- `hub_embed.identity`: `EmbedIdentity(user, claims)`, `resolve_embed_identity`, `verify_sso_identity`. A
  verifier exposes claims by setting `user.sso_claims`; `your_sso_sdk` adapter does so with the token userinfo.
  Reason: provisioning from a token has no session, so data scope kept there was lost.

Fixed
- The adapter needs `your_sso_sdk` >= 0.7.0; with an older SDK it reported "not installed" without saying which
  version is needed. The log now names the version, the client gets a generic "SSO is unavailable"; README
  states the requirement.

`resolve_embed_user`, `verify_sso_token` and the verifier signature are unchanged.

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
