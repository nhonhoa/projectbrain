# Changelog

## 0.7.0

Fixed
- Popups inside an embedded page were off screen: the iframe is as tall as its content, so a `position: fixed`
  modal sits at the top of the iframe, outside the viewport when the parent page is scrolled down.

Added
- Frame: `init()` detects modals (MutationObserver; default selector `.modal.show, [aria-modal="true"],
  dialog[open]`, plus `body.modal-open`) and posts `{type: 'hub-embed:modal', open, top}`. Options `modal: false`
  and `modalSelector`. Manual API `HubEmbedFrame.modal(open, {top})` for other popups.
- Host: on `open` scrolls the popup into view, on close restores the scroll unless the user scrolled; options
  `scrollOnModal: false` and `restoreScrollOnModal: false`; `onEvent('modal', {open, top})`.
- Node + jsdom tests for both scripts (`tests/run_embed.js`, `tests/test_embed_js.py`).

Unchanged: the other messages, Python API.

## 0.6.0

Fixed (security)
- `read_launch_token(..., consume=True)` was read-then-delete: concurrent requests with the same single-use
  token could all get the payload and all open a session. The token is now validated first (signature,
  session, mode) and then claimed atomically with the store's new `claim(session_id, ttl) -> bool`; only the
  first claim gets the payload, the others raise `LaunchTokenInvalid("Launch token was already used.")`. A
  rejected request (wrong mode, bad signature) still does not consume the token. The claim marker lives for
  the token's signed lifetime plus 60 s, so it never expires while the payload can still be read.

Added
- `LaunchStore.claim(session_id, ttl) -> bool`, implemented by `MemoryLaunchStore` (lock) and the Django
  store (`cache.add` of `hub_embed:claimed:<id>`: atomic on Redis, Memcached, the database cache, and on
  LocMemCache within one process).
- `hub_embed.core.NonAtomicConsumeWarning`: a custom store without `claim()` keeps working, but
  `consume=True` on it is still not race-free and warns. Add `claim()` (Redis `SET NX EX`, a unique-key
  `INSERT`); `warnings.filterwarnings("error", category=NonAtomicConsumeWarning)` fails closed instead.
- System check `hub_embed.W004`: the payload cache is FileBasedCache, whose `add()` is not atomic. W001's
  hint no longer suggests the file-based cache.

Unchanged: token format, `consume=False`, the Django API and error types.

## 0.5.0

Changed (breaking)
- The contrib adapter is generic: `hub_embed.contrib.oidc_sdk` replaces the adapter named after one SDK. The
  package names no SSO SDK any more; each app names its own in settings:
  `HUB_EMBED_SSO_SDK_TOKENS` (module with `verify_user_token`, `UserTokenError`, `TrustedClient`,
  `trusted_clients`) and `HUB_EMBED_SSO_SDK_BACKEND` (OIDC auth backend class, for provisioning). Defaults of
  `HUB_EMBED_SSO_VERIFIER` / `HUB_EMBED_SSO_CLAIMS_VERIFIER` point at `hub_embed.contrib.oidc_sdk`. Without
  `HUB_EMBED_SSO_SDK_TOKENS`, SSO launches fail closed with `sso_unavailable`.

Added
- System check `hub_embed.W003`: a contrib verifier is in use but `HUB_EMBED_SSO_SDK_TOKENS` is empty.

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
  allow_test_tokens=False)` over the SSO SDK's token verifier, `frame_headers`, `static_dir`,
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
  dict`), default: the contrib adapter's `verify_caller_claims`.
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
  verifier exposes claims by setting `user.sso_claims`; the contrib adapter does so with the token userinfo.
  Reason: provisioning from a token has no session, so data scope kept there was lost.

Fixed
- The adapter needs a recent SSO SDK; with an older SDK it reported "not installed" without saying which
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
- contrib verifier for an SSO SDK (lazy import, optional).
- `hub_embed.views`: `EmbedViewMixin` (xframe exempt, embeddable 404/403/500 page, user re-fetch) and
  `issue_launch_url`.
- `embed-host.js` / `embed-frame.js`: parent-side mount with origin-checked refresh/resize messages, and
  the frame-side resize observer and refresh button.
- System checks `hub_embed.W001` (LocMemCache without DEBUG) and `hub_embed.W002` (cookie SameSite/Secure).
