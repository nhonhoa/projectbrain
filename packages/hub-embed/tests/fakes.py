from hub_embed.errors import SSO_TOKEN_INVALID, SsoIdentityError

CALLS = []


def fake_verifier(access_token, *, external_user_id=""):
    """Test verifier: token 'user:<name>' returns that user; anything else is rejected."""
    from django.contrib.auth import get_user_model

    CALLS.append((access_token, external_user_id))
    if not access_token.startswith("user:"):
        raise SsoIdentityError("bad token", 401, SSO_TOKEN_INVALID)
    return get_user_model().objects.get(username=access_token[5:])
