import pytest

pytest.importorskip("django")

from django.core import signing
from django.core.cache import cache

from hub_embed.tokens import LaunchTokenInvalid, issue_launch_token, read_launch_token


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()


def test_round_trip():
    token = issue_launch_token({"user_id": 5}, mode="demo")
    payload = read_launch_token(token, allowed_modes=["demo"])
    assert payload == {"user_id": 5, "mode": "demo"}


def test_token_does_not_contain_payload():
    token = issue_launch_token({"secret": "xyz"}, mode="demo")
    assert "xyz" not in token and "xyz" not in signing.b64_decode(token.split(":")[0].encode()).decode(
        errors="ignore"
    )


def test_wrong_mode():
    token = issue_launch_token({}, mode="upload")
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(token, allowed_modes=["demo"])


def test_tampered_token():
    token = issue_launch_token({}, mode="demo")
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(token[:-2] + "xx", allowed_modes=["demo"])


def test_missing_cache_session_and_expiry():
    token = issue_launch_token({}, mode="demo")
    cache.clear()
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(token, allowed_modes=["demo"])


def test_ttl_expiry(monkeypatch):
    token = issue_launch_token({}, mode="demo", ttl=1)
    import time

    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 5)
    # locmem uses time.time() for expiry
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(token, allowed_modes=["demo"])


def test_is_bad_signature_subclass():
    assert issubclass(LaunchTokenInvalid, signing.BadSignature)
    with pytest.raises(signing.BadSignature):
        read_launch_token("garbage", allowed_modes=["demo"])


def test_consume_and_error_types():
    from hub_embed.core import LaunchTokenInvalid as CoreInvalid

    token = issue_launch_token({"user_id": 1}, mode="demo")
    assert read_launch_token(token, allowed_modes=["demo"], consume=True)["user_id"] == 1
    with pytest.raises(LaunchTokenInvalid) as info:
        read_launch_token(token, allowed_modes=["demo"])
    assert isinstance(info.value, signing.BadSignature) and isinstance(info.value, CoreInvalid)
