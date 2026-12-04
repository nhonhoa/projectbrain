"""FastAPI adapter: a provider app built from the README example, driven with TestClient."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from hub_embed.core import (  # noqa: E402
    HmacSigner,
    LaunchTokenInvalid,
    issue_launch_token,
    read_launch_token,
    read_sso_token,
    verify_caller_claims,
)
from hub_embed.errors import EmbedLaunchError  # noqa: E402
from hub_embed.fastapi import (  # noqa: E402
    MemoryLaunchStore,
    embed_error_response,
    frame_headers,
    launch_error_json,
    static_dir,
)

HOST = "https://host.example"
API_KEYS = {"key-shop": "shop"}


class NoVerifier:
    clients = {"cid-shop": None}

    def verify(self, token, *, require_client_code=None):  # only test tokens are used here
        raise AssertionError("not called")


def make_app():
    app = FastAPI()
    store, signer = MemoryLaunchStore(), HmacSigner("s" * 32)
    app.mount("/static/hub_embed", StaticFiles(directory=static_dir()), name="hub_embed")

    @app.post("/api/embed/launch")
    async def launch(request: Request):
        caller = API_KEYS.get(request.headers.get("x-api-key", ""))
        try:
            token = read_sso_token(await request.json(), request.query_params)
            verified = verify_caller_claims(
                token, caller_client_code=caller or "", verifier=NoVerifier(), allow_test_tokens=True
            )
        except EmbedLaunchError as exc:
            return launch_error_json(exc)
        launch = issue_launch_token(store, signer, {"sub": verified.sub, "shop": "S1"}, mode="tx", ttl=60)
        return {"launch_url": f"/embed/launch/{launch}"}

    @app.get("/embed/launch/{token}")
    def open_launch(token: str):
        try:
            payload = read_launch_token(store, signer, token, allowed_modes=["tx"], consume=True)
        except LaunchTokenInvalid as exc:
            return embed_error_response(exc, allowed_origins=[HOST])
        from fastapi.responses import HTMLResponse

        return HTMLResponse(f"sub={payload['sub']}", headers=frame_headers([HOST]))

    @app.get("/embed/denied")
    def denied():
        return embed_error_response("Không đúng cửa hàng.", 403, error_code="shop_denied")

    return app


@pytest.fixture
def client():
    return TestClient(make_app())


def test_full_flow_single_use(client):
    body, headers = {"sso_access_token": "test-sso:u1"}, {"x-api-key": "key-shop"}
    r = client.post("/api/embed/launch", json=body, headers=headers)
    assert r.status_code == 200
    url = r.json()["launch_url"]
    page = client.get(url)
    assert page.status_code == 200 and page.text == "sub=u1"
    assert page.headers["content-security-policy"] == f"frame-ancestors {HOST}"
    assert page.headers["referrer-policy"] == "same-origin"
    again = client.get(url)
    assert again.status_code == 404
    assert "Phiên làm việc đã hết hạn" in again.text and 'id="hub-embed-refresh"' in again.text
    assert "x-frame-options" not in again.headers
    assert again.headers["content-security-policy"] == f"frame-ancestors {HOST}"
    assert again.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "kwargs,status,code",
    [
        ({"json": {"sso_access_token": "test-sso:u1"}}, 403, "sso_caller_unknown"),
        ({"json": {}, "headers": {"x-api-key": "key-shop"}}, 403, "sso_required"),
        ({"json": {}, "headers": {"x-api-key": "key-shop"}, "params": {"sso_access_token": "t"}}, 400,
         "sso_token_in_query"),
        ({"json": {"sso_access_token": "real-token"}, "headers": {"x-api-key": "key-shop"}}, 401,
         "sso_unavailable"),
    ],
)
def test_launch_errors_are_json(client, kwargs, status, code):
    r = client.post("/api/embed/launch", **kwargs)
    assert r.status_code == status
    assert r.json()["error_code"] == code and r.json()["error"]
    assert r.headers["cache-control"] == "no-store"


def test_error_page_from_message(client):
    r = client.get("/embed/denied")
    assert r.status_code == 403
    assert "Không có quyền truy cập" in r.text and "Không đúng cửa hàng." in r.text
    assert 'data-error-code="shop_denied"' in r.text
    assert r.headers["content-type"].startswith("text/html")


def test_error_response_from_launch_error():
    r = embed_error_response(EmbedLaunchError("SSO down", 503, "sso_idp_unavailable"), refresh=False)
    assert r.status_code == 503 and b'id="hub-embed-refresh"' not in r.body
    assert b"sso_idp_unavailable" in r.body


def test_static_files_served(client):
    for name in ("embed-frame.js", "embed-host.js"):
        r = client.get(f"/static/hub_embed/{name}")
        assert r.status_code == 200 and "hub-embed" in r.text
