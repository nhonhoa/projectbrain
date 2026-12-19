# hub-embed

Embed one of your pages in an iframe of another app, with the SSO identity of the user who is looking at it.

Flow: the host app's server calls your launch API with the user's SSO access token in the body, you verify
it, check your own business permission, and answer with a launch URL. The host page puts that URL in an
iframe. The URL holds an opaque signed token; the payload (user id, ...) stays server-side.

Three layers (0.4.0):

- `hub_embed.core`: framework-free (no Django, no FastAPI): launch tokens over a pluggable store, caller SSO
  token verification without creating a user, error types, embeddable error page and frame headers.
- `hub_embed` Django app (`hub-embed[django]`): the API of 0.1-0.3, unchanged, now built on the core.
- `hub_embed.fastapi` (`hub-embed[fastapi]`): responses for a FastAPI provider app. See
  [FastAPI](#fastapi-provider-app).

## Install

```
pip install "hub-embed[django] @ git+https://github.com/nhonhoa/projectbrain@hub-embed-v0.7.0#subdirectory=packages/hub-embed"
pip install "hub-embed[fastapi] @ git+https://github.com/nhonhoa/projectbrain@hub-embed-v0.7.0#subdirectory=packages/hub-embed"
```

Since 0.4.0 Django is an extra: a Django project must install `hub-embed[django]` (plain `hub-embed` installs
only the core). The package names no SSO SDK: the Django default verifier (`hub_embed.contrib.oidc_sdk`)
uses the SDK each app names in `HUB_EMBED_SSO_SDK_TOKENS` / `HUB_EMBED_SSO_SDK_BACKEND`, and the FastAPI path
takes the SDK's token verifier object.

```python
INSTALLED_APPS = [
    # ...
    "django.contrib.staticfiles",
    "hub_embed",
]
```

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `HUB_EMBED_TOKEN_TTL` | `900` | Launch token lifetime (seconds). |
| `HUB_EMBED_TOKEN_SALT` | `"hub_embed.launch"` | Signing salt. |
| `HUB_EMBED_CACHE_ALIAS` | `"default"` | Cache holding payloads and the 60 s identity cache. Use a shared cache (Redis) in production, see check W001. |
| `HUB_EMBED_SSO_SDK_TOKENS` | `""` | Contrib adapter: dotted path of your SSO SDK module with `verify_user_token`, `UserTokenError`, `TrustedClient`, `trusted_clients`. Empty: SSO launches fail with `sso_unavailable` (check W003). |
| `HUB_EMBED_SSO_SDK_BACKEND` | `""` | Contrib adapter: dotted path of your SSO SDK's OIDC auth backend class (`get_or_create_user`), used to provision users. |
| `HUB_EMBED_SSO_VERIFIER` | `"hub_embed.contrib.oidc_sdk.verify_and_provision"` | Dotted path to `(access_token, *, external_user_id="") -> User`, raising `SsoIdentityError`. |
| `HUB_EMBED_SSO_TRUSTED_CLIENTS` | `[]` | Extra trusted OIDC client ids (contrib adapter). The SDK already trusts the app's own client. |
| `HUB_EMBED_SSO_CLIENT_CODE` | `SSO_CLIENT_CODE` | Client code the user must be granted (contrib adapter). |
| `HUB_EMBED_SSO_CLAIMS_VERIFIER` | `"hub_embed.contrib.oidc_sdk.verify_caller_claims"` | Dotted path to `(access_token, *, caller_client_code) -> dict` (claims with `sub`), raising `SsoIdentityError`. Used by `verify_caller_token`. |
| `HUB_EMBED_SSO_CALLER_CLIENTS` | `{}` | Caller client code -> OIDC client id, or `{"client_id": ..., "slug": ...}` (contrib adapter, `verify_caller_token`). Unlisted callers are refused. |
| `HUB_EMBED_SSO_TEST_TOKENS_ALLOWED` | `False` | Accept fake `test-sso:<sub>` tokens (contrib adapter). Never in production. |
| `HUB_EMBED_SSO_TEST_USER_LOOKUP` | username == sub | Dotted path to `(sub) -> User \| None` for fake tokens. |

System checks: `hub_embed.W001` (cache is LocMemCache and DEBUG is off: tokens are lost on restart and not
shared between processes), `hub_embed.W002` (informational: `SESSION_COOKIE_SAMESITE` is not `None` or
`SESSION_COOKIE_SECURE` is off; only matters for embeds that rely on the Django session), `hub_embed.W004`
(cache is FileBasedCache: its `add()` is not atomic, so a single-use token can be accepted twice by concurrent
requests).

## API

```python
from hub_embed.tokens import issue_launch_token, read_launch_token, LaunchTokenInvalid
from hub_embed.errors import EmbedLaunchError, SsoIdentityError
from hub_embed.identity import SSO_TOKEN_FIELD, read_sso_token, resolve_embed_user
from hub_embed.views import EmbedViewMixin, issue_launch_url

issue_launch_token(payload: dict, *, mode: str, ttl: int | None = None) -> str
read_launch_token(token: str, *, allowed_modes: Iterable[str], consume=False) -> dict  # LaunchTokenInvalid
read_sso_token(data, query_params) -> str            # 400 sso_token_in_query if in the query string
resolve_embed_user(data, query_params, *, require_sso=True)  # User | None; 403 sso_required
verify_caller_token(data, query_params, *, caller_client_code) -> VerifiedClaims  # no User, see below
issue_launch_url(request, url_name, payload, *, mode, ttl=None) -> str
```

Error codes (`hub_embed.errors`): `sso_required` (403), `sso_token_invalid` (401, refresh the token and
retry), `sso_token_denied` (403), `sso_unavailable` (401), `sso_idp_unavailable` (503, retry later, do not log
the user out), `sso_token_in_query` (400), `sso_wrong_client` (403, token not issued to the calling client),
`sso_caller_unknown` (403, no or unconfigured caller client code).

## Minimal example

Launch API (the caller is authenticated by your own service-client auth; `sso_access_token` goes in the body):

```python
# api.py
from rest_framework.response import Response
from rest_framework.views import APIView

from hub_embed.errors import EmbedLaunchError
from hub_embed.identity import resolve_embed_user
from hub_embed.views import issue_launch_url


class ReportLaunchView(APIView):
    authentication_classes = [MyServiceClientAuthentication]   # your own server-to-server auth

    def post(self, request, report_id):
        try:
            user = resolve_embed_user(request.data, request.query_params, require_sso=True)
        except EmbedLaunchError as exc:
            return Response(exc.as_response_data(), status=exc.status_code)
        if not user_can_view_report(user, report_id):           # your business permission
            return Response({"error": "No access."}, status=403)
        url = issue_launch_url(
            request, "embed-report", {"user_id": user.pk, "report_id": report_id}, mode="report"
        )
        return Response({"launch_url": url})
```

Embed view (re-checks permission on every request, POSTs included):

```python
# views.py
from django.core.exceptions import PermissionDenied
from django.views import View

from hub_embed.views import EmbedViewMixin


class EmbeddedReportView(EmbedViewMixin, View):
    allowed_modes = ("report",)

    def _check(self):
        if self.embed_user is None or not user_can_view_report(self.embed_user, self.launch_payload["report_id"]):
            raise PermissionDenied("No access.")

    def get(self, request, token):
        self._check()
        return render(request, "report.html", {"report_id": self.launch_payload["report_id"]})

    def post(self, request, token):
        self._check()        # the token proves a launch happened, not that this action is allowed
        ...

# urls.py
path("embed/report/<str:token>/", EmbeddedReportView.as_view(), name="embed-report")
```

The mixin removes `X-Frame-Options` for the view and renders Http404 / invalid token (404), PermissionDenied
(403) and unexpected errors (500, logged; re-raised only when DEBUG) with `hub_embed/embed_error.html`, which has a "Lam moi"
(refresh) button. Without this, Django's default error pages carry `X-Frame-Options: SAMEORIGIN` and the
iframe only shows "refused to connect". Remember your clickjacking policy: embed views must also allow the
host in `Content-Security-Policy: frame-ancestors`.

Host page (on the other app):

```html
{% load static %}
<iframe id="report" style="width:100%;border:0"></iframe>
<script src="{% static 'hub_embed/embed-host.js' %}"></script>
<script>
  HubEmbed.mount(document.getElementById('report'), {
    getLaunchUrl: async () => {
      const r = await fetch('/my-backend/launch-report/', {method: 'POST'});   // your backend calls the launch API
      return (await r.json()).launch_url;
    },
  });
</script>
```

Inside the iframe page, optionally include `hub_embed/embed-frame.js` and call `HubEmbedFrame.init()`: it posts
the document height (`hub-embed:resize`) and turns any `[data-hub-embed-refresh]` element into a refresh
button (`hub-embed:refresh`). The host only accepts messages from the iframe's own window and origin.

### postMessage protocol

| Message (frame -> host) | Sent by | Host does |
|---|---|---|
| `{type: 'hub-embed:resize', height}` | `init()`, on every height change | sets the iframe height |
| `{type: 'hub-embed:refresh'}` | click on `[data-hub-embed-refresh]` | `getLaunchUrl()` again, reloads |
| `{type: 'hub-embed:navigate', path}` | `init()` on load and on `popstate` (pathname + search) | `onEvent('navigate', {path})` |
| `{type: 'hub-embed:event', name, data}` | `HubEmbedFrame.emit(name, data)` | `onEvent(name, data)` |
| `{type: 'hub-embed:modal', open, top}` | `init()` when a modal opens/closes; `HubEmbedFrame.modal(open)` | scrolls the popup into view / restores, then `onEvent('modal', {open, top})` |

```js
// frame
HubEmbedFrame.init({parentOrigin: 'https://host.example'});   // targetOrigin; '*' when omitted
HubEmbedFrame.emit('invoice-saved', {id: 42});
// host
HubEmbed.mount(iframe, {getLaunchUrl, onEvent: (name, data) => { if (name === 'navigate') { /* data.path */ } }});
```

Pass `parentOrigin` whenever a message may carry anything sensitive: without it messages go to `'*'`.
`init({navigate: false})` turns off the navigate messages. The embeddable error pages emit `error` with
`{status, error_code}`. Old hosts ignore the new message types; old frames never send them.

### Popups inside the iframe (0.7.0)

Gotcha: the host makes the iframe as tall as its content, so the iframe never scrolls and its viewport is the
whole iframe. A `position: fixed` popup (Bootstrap modal, `<dialog>`, any overlay) is placed against that
viewport: at the TOP of the iframe (or in the middle of it when centered), which is off screen once the parent
page is scrolled down. On a phone the user sees the backdrop flash and nothing else.

The package handles it on both sides:

- Frame: `init()` watches the DOM (MutationObserver) and posts `hub-embed:modal` when something matching
  `modalSelector` (default `.modal.show, [aria-modal="true"], dialog[open]`, hidden elements ignored) or
  `body.modal-open` appears or goes away. `top` is the distance from the top of the document to the popup box
  (`.modal-dialog` when there is one). `init({modal: false})` turns detection off;
  `init({modalSelector: '.my-popup.open'})` replaces the selector.
- Popups the detector does not see: `HubEmbedFrame.modal(true, {top: 120})` / `HubEmbedFrame.modal(false)`.
- Host: on `open` it scrolls the popup into view when it is not already in the upper part of the screen
  (`iframe.scrollIntoView({block: 'start'})`, then by `top`), and on close puts the page back where it was
  unless the user scrolled meanwhile. `mount(iframe, {scrollOnModal: false})` turns both off,
  `{restoreScrollOnModal: false}` only the restore. A sticky header on the host page: give the iframe
  `scroll-margin-top: <header height>`. Hosts can also react in `onEvent('modal', {open, top})`.

Both sides must be 0.7.0 or later: an old frame never sends `hub-embed:modal`, an old host ignores it.

## Claims and data scope

A launch from a token creates no session, so scope that a browser login stores there is not available. Use
`resolve_embed_identity` and derive the scope from the claims, then check it and put only what the embed view
needs into the launch payload:

```python
identity = resolve_embed_identity(request.data, request.query_params)
scope = get_data_scope(identity.claims)   # your SDK's claim reader
```

An empty `claims` means "unknown": deny scoped access rather than allow everything.

## Verify only, for the caller's client (no user provisioning)

When the end users of the embedding app (e.g. shop staff) are granted the caller's SSO client but not yours,
`resolve_embed_identity` rejects them: it provisions a local user through your own client. Use
`verify_caller_token` instead. It checks that the token was issued to the caller's client (`azp`), that the
user has access to that client (`allowed_client_codes`), and returns the verified claims; no `User` is created
or looked up.

The caller client code is YOUR decision, derived from how the calling service authenticated (API key, service
account). Never read it from the request body, query string or headers.

```python
# settings.py
HUB_EMBED_SSO_CALLER_CLIENTS = {
    "shop-client": "<OIDC client id of shop-client>",
    "portal-app": {"client_id": "<OIDC client id of portal-app>", "slug": "portal-app"},
}

# api.py
from hub_embed.errors import EmbedLaunchError
from hub_embed.identity import verify_caller_token
from hub_embed.views import issue_launch_url


class ShopReportLaunchView(APIView):
    authentication_classes = [MyServiceClientAuthentication]   # sets request.auth to the service client

    def post(self, request, report_id):
        caller_code = request.auth.sso_client_code              # your mapping: service client -> client code
        try:
            verified = verify_caller_token(request.data, request.query_params, caller_client_code=caller_code)
        except EmbedLaunchError as exc:
            return Response(exc.as_response_data(), status=exc.status_code)
        scope = get_data_scope(verified.claims)                 # your SDK's claim reader
        if not scope_allows_report(scope, report_id):            # your business permission
            return Response({"error": "No access."}, status=403)
        url = issue_launch_url(
            request, "embed-report",
            {"sub": verified.subject, "client_code": verified.client_code, "report_id": report_id},
            mode="report",
        )
        return Response({"launch_url": url})
```

The payload has no `user_id`, so `EmbedViewMixin.embed_user` is `None`: the embed view checks
`launch_payload` itself. With the contrib adapter the SDK gets only the caller's client as trusted, so a
token issued to another client fails with `sso_wrong_client` before any network call; a caller missing from
`HUB_EMBED_SSO_CALLER_CLIENTS` gets `sso_caller_unknown`; a user not granted the caller's client gets
`sso_token_denied`. Results are cached 60 s per (token, caller client code). A custom claims verifier:

```python
HUB_EMBED_SSO_CLAIMS_VERIFIER = "myapp.sso.verify_claims"

def verify_claims(access_token, *, caller_client_code):
    ...  # return the verified claims (with "sub") or raise SsoIdentityError(message, status_code, error_code)
```

## Custom verifier

```python
HUB_EMBED_SSO_VERIFIER = "myapp.sso.verify"

def verify(access_token, *, external_user_id=""):
    ...  # return a User or raise hub_embed.errors.SsoIdentityError(message, status_code, error_code)
```

To expose the token claims, the verifier sets `user.sso_claims` (a dict) on the user it returns; otherwise
`identity.claims` is `{}`. The result is cached 60 s per (token, external_user_id) as the user pk plus those
claims (they may hold personal data such as email or name: use a private cache); the user is re-fetched and must
be active. Test tokens (`test-sso:`) always give empty claims.
The contrib adapter lives in `hub_embed.contrib.oidc_sdk`; it never names an SDK, the app's settings do:

```python
HUB_EMBED_SSO_SDK_TOKENS = "your_sso_sdk.user_token"
HUB_EMBED_SSO_SDK_BACKEND = "your_sso_sdk.auth_backend.YourOIDCBackend"
```

## FastAPI provider app

The core never imports a framework; `hub_embed.fastapi` only builds responses. Plug your own store (database,
Redis) into the launch tokens: `MemoryLaunchStore` is for tests and development only.

```python
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from your_sso_sdk_core import TrustedClient, UserTokenVerifier   # your SSO SDK's token verifier

from hub_embed.core import (
    HmacSigner, LaunchTokenInvalid, issue_launch_token, read_launch_token, read_sso_token, verify_caller_claims,
)
from hub_embed.errors import EmbedLaunchError
from hub_embed.fastapi import embed_error_response, frame_headers, launch_error_json, static_dir

app = FastAPI()
app.mount("/static/hub_embed", StaticFiles(directory=static_dir()), name="hub_embed")

store = MyRedisLaunchStore()           # set(id, payload, ttl) / get(id) / delete(id) / claim(id, ttl) -> bool
signer = HmacSigner(settings.SECRET_KEY, salt="hub_embed.launch")
# One verifier per calling client, trusting ONLY that client's OIDC client id. Create once, reuse.
verifiers = {"shop-client": UserTokenVerifier(settings.SSO_URL, [TrustedClient("<cid of shop-client>", "shop")])}
HOST_ORIGINS = ["https://host.example"]


@app.post("/api/embed/launch")
async def launch(request: Request):
    caller = authenticate_service_client(request)   # YOUR server-to-server auth -> caller client code
    try:
        token = read_sso_token(await request.json(), request.query_params)   # 400 if in the query string
        verified = verify_caller_claims(token, caller_client_code=caller, verifier=verifiers[caller])
    except EmbedLaunchError as exc:
        return launch_error_json(exc)                # {"error", "error_code"}, status 400/401/403/503
    user = find_local_user_by_sub(verified.sub)      # your mapping; no user is created by hub_embed
    if user is None or not allowed(user, ...):
        return launch_error_json(EmbedLaunchError("No access.", 403, "no_access"))
    launch = issue_launch_token(store, signer, {"user_id": user.id}, mode="tx", ttl=120)
    return {"launch_url": str(request.url_for("embed_launch", token=launch))}


@app.get("/embed/launch/{token}", name="embed_launch")
def embed_launch(token: str):
    try:
        payload = read_launch_token(store, signer, token, allowed_modes=["tx"], consume=True)   # single use
    except LaunchTokenInvalid as exc:
        return embed_error_response(exc, allowed_origins=HOST_ORIGINS)   # 404 "session expired" + refresh
    ...  # start your embed session, then render the page with frame_headers(HOST_ORIGINS)
    return HTMLResponse(render_page(payload), headers=frame_headers(HOST_ORIGINS))
```

Signatures (`hub_embed.core`, re-exported names in `hub_embed.fastapi` where noted):

```python
class LaunchStore(Protocol):
    def set(self, session_id: str, payload: dict, ttl: int) -> None: ...
    def get(self, session_id: str) -> dict | None: ...
    def delete(self, session_id: str) -> None: ...
    def claim(self, session_id: str, ttl: int) -> bool: ...   # atomic "first caller wins" marker, kept >= ttl s
        # Redis: SET <prefix><id> 1 NX EX <ttl>; SQL: INSERT into a unique-key table, False on conflict.
        # Without claim(), consume=True is read-then-delete (two concurrent requests can both pass) and
        # warns NonAtomicConsumeWarning; turn that warning into an error to fail closed.
class Signer(Protocol):
    def dumps(self, obj: dict) -> str: ...
    def loads(self, token: str) -> dict: ...      # raise on a bad token
HmacSigner(secret_key, *, salt="hub_embed.launch", max_age=None)
MemoryLaunchStore()                               # also hub_embed.fastapi.MemoryLaunchStore; tests/dev only

issue_launch_token(store, signer, payload: dict, *, mode: str, ttl: int = 900) -> str
read_launch_token(store, signer, token: str, *, allowed_modes, consume: bool = False) -> dict
    # raises hub_embed.core.LaunchTokenInvalid; consume=True: validated (signature, session, mode) first,
    # then store.claim(), then the payload is deleted; only one concurrent request wins and a rejected
    # (e.g. wrong-mode) request does not burn the token
read_sso_token(body, query) -> str                # 400 sso_token_in_query
verify_caller_claims(access_token: str, *, caller_client_code: str, verifier, caller_client_id=None,
                     cache=<in-process 60 s cache>, allow_test_tokens: bool = False) -> VerifiedClaims
VerifiedClaims(claims: dict, client_code: str, subject: str)   # .sub .username .azp properties
frame_headers(allowed_origins) -> dict            # CSP frame-ancestors + Referrer-Policy: same-origin
static_dir() -> pathlib.Path

# hub_embed.fastapi
embed_error_response(exc_or_message, status_code=None, *, error_code="", refresh=True,
                     allowed_origins=None) -> HTMLResponse
launch_error_json(exc: EmbedLaunchError) -> JSONResponse
```

`verify_caller_claims` checks that the token was issued to the caller's client (`azp`, checked again after the
verifier) and that the user is granted `caller_client_code`; errors map to the same codes as the Django path
(`sso_wrong_client`, `sso_token_denied`, `sso_token_invalid` also for an expired token, `sso_idp_unavailable`
503, `sso_unavailable` for an unexpected verifier error: fail closed). Results are cached 60 s (never past the
token's `exp`) keyed by sha256 of (token, caller code, client id); `cache=None` disables it. The verifier must
trust exactly one client, or pass `caller_client_id`. Fake `test-sso:<sub>` tokens only with
`allow_test_tokens=True`.

`frame_headers` uses `Referrer-Policy: same-origin`, never `no-referrer`: with `no-referrer` the browser sends
`Origin: null` on form POSTs and CSRF origin checks fail. The error page inlines `embed-frame.js`, so it works
without the static mount.
