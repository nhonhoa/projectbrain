"""Framework-free core of hub_embed: importable without Django or FastAPI.

Launch tokens over a pluggable store, caller SSO token verification without creating a user, the shared error
types, and helpers for embeddable pages. :mod:`hub_embed.fastapi` and the Django app build on it.
"""

from hub_embed.core.page import frame_headers, render_error_page, static_dir
from hub_embed.core.sso import (
    CALLER_SDK_ERROR_MAP,
    SDK_ERROR_MAP,
    SSO_TOKEN_FIELD,
    TEST_TOKEN_PREFIX,
    MemoryTTLCache,
    VerifiedClaims,
    read_sso_token,
    verify_caller_claims,
)
from hub_embed.core.tokens import (
    HmacSigner,
    LaunchStore,
    LaunchTokenInvalid,
    MemoryLaunchStore,
    NonAtomicConsumeWarning,
    Signer,
    issue_launch_token,
    read_launch_token,
)
from hub_embed.errors import EmbedLaunchError, SsoIdentityError

__all__ = [
    "CALLER_SDK_ERROR_MAP",
    "SDK_ERROR_MAP",
    "SSO_TOKEN_FIELD",
    "TEST_TOKEN_PREFIX",
    "EmbedLaunchError",
    "HmacSigner",
    "LaunchStore",
    "LaunchTokenInvalid",
    "MemoryLaunchStore",
    "MemoryTTLCache",
    "NonAtomicConsumeWarning",
    "Signer",
    "SsoIdentityError",
    "VerifiedClaims",
    "frame_headers",
    "issue_launch_token",
    "read_launch_token",
    "read_sso_token",
    "render_error_page",
    "static_dir",
    "verify_caller_claims",
]
