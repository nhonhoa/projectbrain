# Changelog

## 0.4.0

Changed
- Django is an extra: install `hub-embed[django]` in a Django project (plain `hub-embed` is the core only).
  The Django API and behaviour are unchanged; `hub_embed.tokens` now runs on the core with the Django cache as
  store and `django.core.signing` as signer (same token format). `hub_embed.tokens.LaunchTokenInvalid` is
  still a `signing.BadSignature`, and also a `hub_embed.core.LaunchTokenInvalid`.
- `VerifiedClaims` and `read_sso_token` moved to `hub_embed.core` (still importable from
  `hub_embed.identity`); `VerifiedClaims` gained `sub`, `username` and `azp` properties.

Added
- `hub_embed.core` (no Django): `LaunchStore` protocol, `Signer` protocol, `HmacSigner` (stdlib HMAC),
  `MemoryLaunchStore`, `issue_launch_token(store, signer, payload, *, mode, ttl=900)`,
  `read_launch_token(store, signer, token, *, allowed_modes, consume=False)` (`consume=True`: single use),
  `verify_caller_claims(access_token, *, caller_client_code, verifier, caller_client_id=None, cache=...,
  allow_test_tokens=False)` over a `your_sso_sdk_core.UserTokenVerifier`, `frame_headers`, `static_dir`,
  `render_error_page`.
- `hub_embed.fastapi`: `embed_error_response`, `launch_error_json`, `frame_headers`, `static_dir`,
  `MemoryLaunchStore`.
- Django `read_launch_token(..., consume=False)`.
- postMessage: `HubEmbedFrame.emit(name, data)` -> `hub-embed:event`; `hub-embed:navigate` sent by
  `init()` on load and `popstate`; host `mount(..., {onEvent})` receives both. `init({parentOrigin})` sets
  the targetOrigin (was always `'*'`). Backward compatible both ways.

## 0.3.0

Added
- `hub_embed.identity.verify_caller_token(data, query_params, *, caller_client_code) -> VerifiedClaims(claims,
  client_code, subject)`: verify-only path, no local user created or looked up. For callers whose end users
  are granted the caller's SSO client, not the provider app's, so `resolve_embed_identity` rejected them.
  The token must be issued to the caller's client and the user must have access to that client. The caller
  code comes from the provider app's own service-client auth, never from the request. 60 s cache keyed by
  sha256 of (token, caller client code, verifier).
- Setting `HUB_EMBED_SSO_CLAIMS_VERIFIER` (claims-only verifier, `(access_token, *, caller_client_code) ->
  dict`), default `hub_embed.contrib.your_sso_sdk.verify_caller_claims`.
- Setting `HUB_EMBED_SSO_CALLER_CLIENTS` (contrib adapter): caller client code -> OIDC client id (or
  `{"client_id", "slug"}`). The SDK gets only that client as trusted, so a token issued to another client is
  refused before any network call; the result's client id and `azp` are checked again.
- Error codes `sso_wrong_client` (403, token not issued to the caller's client) and `sso_caller_unknown` (403,
  no caller client code, or not configured).

Unchanged: `resolve_embed_user`, `resolve_embed_identity`, `verify_sso_token`, `verify_sso_identity`,
`HUB_EMBED_SSO_VERIFIER` and its signature, and the error codes of the provisioning path.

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
