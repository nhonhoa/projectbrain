# hub-embed

A reusable Django app for embedding one of your pages in an iframe of another app, with the SSO identity of
the user who is looking at it.

Flow: the host app's server calls your launch API with the user's SSO access token in the body, you verify
it, check your own business permission, and answer with a launch URL. The host page puts that URL in an
iframe. The URL holds an opaque signed token; the payload (user id, ...) stays in your cache.

## Install

```
pip install "hub-embed @ git+https://github.com/nhonhoa/projectbrain@hub-embed-v0.3.0#subdirectory=packages/hub-embed"
```

The default verifier (`hub_embed.contrib.your_sso_sdk`) needs `your_sso_sdk` >= 0.7.0.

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
| `HUB_EMBED_SSO_VERIFIER` | `"hub_embed.contrib.your_sso_sdk.verify_and_provision"` | Dotted path to `(access_token, *, external_user_id="") -> User`, raising `SsoIdentityError`. |
| `HUB_EMBED_SSO_TRUSTED_CLIENTS` | `[]` | Extra trusted OIDC client ids (contrib adapter). The SDK already trusts the app's own client. |
| `HUB_EMBED_SSO_CLIENT_CODE` | `SSO_CLIENT_CODE` | Client code the user must be granted (contrib adapter). |
| `HUB_EMBED_SSO_CLAIMS_VERIFIER` | `"hub_embed.contrib.your_sso_sdk.verify_caller_claims"` | Dotted path to `(access_token, *, caller_client_code) -> dict` (claims with `sub`), raising `SsoIdentityError`. Used by `verify_caller_token`. |
| `HUB_EMBED_SSO_CALLER_CLIENTS` | `{}` | Caller client code -> OIDC client id, or `{"client_id": ..., "slug": ...}` (contrib adapter, `verify_caller_token`). Unlisted callers are refused. |
| `HUB_EMBED_SSO_TEST_TOKENS_ALLOWED` | `False` | Accept fake `test-sso:<sub>` tokens (contrib adapter). Never in production. |
| `HUB_EMBED_SSO_TEST_USER_LOOKUP` | username == sub | Dotted path to `(sub) -> User \| None` for fake tokens. |

System checks: `hub_embed.W001` (cache is LocMemCache and DEBUG is off: tokens are lost on restart and not
shared between processes), `hub_embed.W002` (informational: `SESSION_COOKIE_SAMESITE` is not `None` or
`SESSION_COOKIE_SECURE` is off; only matters for embeds that rely on the Django session).

## API

```python
from hub_embed.tokens import issue_launch_token, read_launch_token, LaunchTokenInvalid
from hub_embed.errors import EmbedLaunchError, SsoIdentityError
from hub_embed.identity import SSO_TOKEN_FIELD, read_sso_token, resolve_embed_user
from hub_embed.views import EmbedViewMixin, issue_launch_url

issue_launch_token(payload: dict, *, mode: str, ttl: int | None = None) -> str
read_launch_token(token: str, *, allowed_modes: Iterable[str]) -> dict   # raises LaunchTokenInvalid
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
`launch_payload` itself. With the `your_sso_sdk` adapter the SDK gets only the caller's client as trusted, so a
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
The `your_sso_sdk` adapter lives in `hub_embed.contrib.your_sso_sdk` and is the only place that mentions the SDK.
