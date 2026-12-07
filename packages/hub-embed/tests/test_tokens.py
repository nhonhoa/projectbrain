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


def test_consume_race_only_one_request_wins(monkeypatch):
    """Two concurrent consume=True reads of one token: both cache reads happen before either deletes."""
    import threading

    from hub_embed.tokens import DjangoCacheLaunchStore

    token = issue_launch_token({"user_id": 1}, mode="demo")
    barrier = threading.Barrier(2, timeout=5)
    real_get = DjangoCacheLaunchStore.get

    def get_then_wait(self, session_id):
        payload = real_get(self, session_id)
        barrier.wait()
        return payload

    monkeypatch.setattr(DjangoCacheLaunchStore, "get", get_then_wait)
    ok, failed = [], []

    def worker():
        try:
            ok.append(read_launch_token(token, allowed_modes=["demo"], consume=True))
        except LaunchTokenInvalid as exc:
            failed.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert len(ok) == 1 and len(failed) == 1, (ok, failed)


def test_consume_claim_marker_ttl_and_wrong_mode(monkeypatch):
    from hub_embed import tokens

    token = issue_launch_token({}, mode="demo", ttl=40)
    added = []
    real_add = cache.add
    monkeypatch.setattr(cache, "add", lambda key, value, timeout=None: added.append(timeout) or real_add(
        key, value, timeout=timeout))
    with pytest.raises(LaunchTokenInvalid):
        read_launch_token(token, allowed_modes=["other"], consume=True)
    assert added == []  # a wrong-mode request neither claims nor burns the token
    read_launch_token(token, allowed_modes=["demo"], consume=True)
    assert len(added) == 1 and added[0] >= 40
    assert tokens.DjangoCacheLaunchStore().claim("x", 5) and not tokens.DjangoCacheLaunchStore().claim("x", 5)


def test_consume_and_error_types():
    from hub_embed.core import LaunchTokenInvalid as CoreInvalid

    token = issue_launch_token({"user_id": 1}, mode="demo")
    assert read_launch_token(token, allowed_modes=["demo"], consume=True)["user_id"] == 1
    with pytest.raises(LaunchTokenInvalid) as info:
        read_launch_token(token, allowed_modes=["demo"])
    assert isinstance(info.value, signing.BadSignature) and isinstance(info.value, CoreInvalid)
