---
title: Client SDK and public API
summary: Layers, errors, security, versioning and tests for an SDK that other apps install to call a service.
when: building or changing a client SDK, the public API it wraps, or a service that other apps call
---
The provider of a service ships an SDK that the consumer installs and uses at once, without hiding
the API: the consumer can still call HTTP directly.

1. **Four layers**, each built on the one below; consumers use whichever they like.
   - Raw request: a public `client.request(method, path, json=, params=, headers=)` that adds
     authentication, timeout, retry and the SDK version header, parses the body and raises typed
     errors. It is the way out for endpoints the SDK does not wrap yet.
   - Typed functions: one per endpoint, named parameters, dataclass or TypedDict results (never a
     bare dict), unknown fields kept so a newer server does not break an older SDK.
   - Helpers: launch URLs, proxy for embedded pages, webhook signature check, formatting. A helper
     never calls an endpoint the typed layer lacks. An embed proxy forwards only GET and HEAD for an
     allow-list of paths and never forwards `Cookie`, `Authorization` or `Set-Cookie`.
   - Optional framework adapters as extras (`pkg[django]`); the core imports without any framework.
2. **Errors, timeouts, retries.** One root error class and subclasses by handling: configuration or
   authentication (no retry), forbidden, not found, conflict or business rule, transient (retry).
   Errors carry a machine-readable `code`, the `status` and the server's `request_id`. The `code` is
   a stable string: clients branch on it, never on the HTTP status or the message text. A default
   timeout is mandatory and documented. Retry only network errors, 5xx and 429, and only for safe
   operations or ones with an idempotency key; honor `Retry-After`.
3. **Security.**
   - The service key or token stays on the consumer's server; no SDK function hands it to a browser.
     A browser gets only a short-lived, single-use launch URL tied to one mode. The launch code
     travels in the URL fragment or a POST body: a value in the path or query ends up in server
     logs and referrers.
   - No token in a query string, neither the service key nor a user's SSO token: use a header or the
     body.
   - The provider limits each key by scope (paths or parameters, store or client) and checks it on
     the server; a key without a declared scope is denied.
   - Webhooks are signed (HMAC with a timestamp), delivered at least once, deduplicated by `event_id`;
     the SDK offers the verification function.
4. **Evolving the API.** Only add, never change a meaning: new fields are optional with defaults.
   The server rejects unknown fields in a request (400); the client ignores unknown fields in a
   response. A new variant of an operation is an optional field (for example `kind`) on the same
   endpoint, not a new endpoint. The service describes itself (see `capabilities` below) and clients
   read from it instead of hard-coding.
5. **Versions.**
   - Semver, tags `<package>-vX.Y.Z`, a CHANGELOG entry per release that states the minimum server
     version it needs; consumers pin the tag.
   - The provider's repo is the only source of the SDK. A consumer that vendors a copy does not edit
     it: a hot fix there is a local fork, and the patch goes back upstream.
   - The API has a version prefix (`/api/v1/`); a breaking change opens `v2` and `v1` stays until all
     consumers moved.
   - `GET /api/v1/capabilities` returns `server_version`, `api_versions`, `min_sdk_version`,
     `recommended_sdk_version` and enabled features. The SDK sends its version in a header and has
     `check_compatibility()`, and the provider logs which SDK versions call it. A test compares
     `recommended_sdk_version` with the newest SDK so it is not typed by hand and forgotten.
   - Removing a function: `DeprecationWarning` with `stacklevel`, the old name kept as an alias for
     at least one minor release. Major upgrades come with step-by-step upgrade notes.
   - `__version__`, `pyproject.toml`, the tag and the CHANGELOG say the same version; a test or the
     release script checks it. A build without git vendors a wheel instead of installing from git.
   - A breaking change is announced to every app that uses the SDK (`pbrain consumers`) before release.
   - Upgrading an app: read the CHANGELOG from the pinned version, upgrade in a commit of its own,
     and open every screen that calls the SDK.
6. **Documentation.** The README opens with "3 steps" (install, set environment variables, one call
   that works). Public API documentation lists every endpoint the SDK uses, with error codes. A long
   business contract stays in the provider's own wiki; shared pages only point to it.
7. **Tests on both sides.** The provider keeps contract samples (request, response, error codes) in
   its repo; server tests and SDK tests run against the same samples. The SDK has a replaceable
   transport or fake client so consumers test without a server, and a sample consumer site that runs.
   The tests of the last release run unchanged on new code (no regression), and an adapter has a
   test that imports the SDK without the framework installed. A client accepts a session from the
   caller or shares one per process instead of opening one per call.
8. **A consumer without access to the provider's repo still builds and runs in full.** An app that
   uses another project's private SDK must install on a machine and by a git user that cannot read
   that repo (or reach its folder on disk), with every feature on.
   - The app carries prebuilt wheels in its own repo (`vendor/<sdk>-wheels/*.whl`) and a
     `requirements-<sdk>-offline.txt` that pins the exact versions. The git-based requirements file
     stays for people who have access; the offline file is a parallel path, not a replacement.
   - Build each wheel from the provider's release tag (`git archive <tag>`, then `pip wheel
     --no-deps`), never from a working tree with uncommitted changes, and never install it editable
     (`-e`) from a sibling project folder: that ties the deployment to the developer's disk.
   - An upgrade is one commit: bump the tag in the git file, rebuild the wheel, bump the pin in the
     offline file.
   - Done means: the wheel installs into a clean virtualenv, the package imports, and the app starts
     with the feature enabled. A feature switch (`<FEATURE>_ENABLED=0`) is only for a machine that
     cannot reach the service itself, never a way around a missing SDK. State in the README which
     service URL and token the SDK needs at run time, because an installed SDK does not help when
     the service is unreachable.
