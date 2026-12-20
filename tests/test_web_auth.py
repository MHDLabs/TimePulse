"""Browser authentication state and HTTP boundary regression tests."""

from http.cookies import SimpleCookie
from types import SimpleNamespace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from timepulse.web_auth import AUTH_HTML, COOKIE_NAME, AuthWebServer, _browser_state_after_code


@pytest.mark.parametrize(
    ("auth_state", "browser_state"),
    [
        ("password_required", "password"),
        ("code", "code"),
        ("password", "password"),
        ("finishing", "finishing"),
        ("completed", "completed"),
    ],
)
def test_browser_state_matches_authentication_service_state(auth_state, browser_state):
    assert _browser_state_after_code(auth_state) == browser_state


class FakeAuthService:
    def __init__(self):
        self.calls = []
        self.browser_step = "code"

    async def exchange_link(self, token):
        self.calls.append(("exchange_link", token))
        return "browser-cookie" if token == "valid-link" else None

    async def browser_state(self, browser_token):
        self.calls.append(("browser_state", browser_token))
        return self.browser_step if browser_token == "browser-cookie" else None

    async def submit_code(self, browser_token, code):
        self.calls.append(("submit_code", browser_token, code))
        return "password_required", None

    async def submit_password(self, browser_token, password):
        self.calls.append(("submit_password", browser_token, password))
        return "completed"

    async def retry_finalize(self, browser_token):
        self.calls.append(("retry_finalize", browser_token))


@pytest.fixture
async def web_client():
    settings = SimpleNamespace(
        public_host="timepulse.example",
        public_base_url="https://timepulse.example",
        auth_link_ttl=300,
    )
    auth = FakeAuthService()
    server = TestServer(AuthWebServer(settings, auth).create_app())
    client = TestClient(server)
    await client.start_server()
    try:
        yield client, auth
    finally:
        await client.close()


def public_headers(*, origin=False):
    headers = {
        "Host": "timepulse.example",
        "X-Forwarded-Proto": "https",
    }
    if origin:
        headers["Origin"] = "https://timepulse.example"
    return headers


def browser_cookie_header():
    return {"Cookie": f"{COOKIE_NAME}=browser-cookie"}


@pytest.mark.asyncio
async def test_health_endpoint_is_available_and_sets_baseline_security_headers(web_client):
    client, _ = web_client

    response = await client.get("/health")
    payload = await response.json()

    assert response.status == 200
    assert payload == {"status": "ok", "service": "timepulse"}
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store, max-age=0"


@pytest.mark.asyncio
async def test_auth_page_requires_expected_host_and_forwarded_https(web_client):
    client, _ = web_client

    missing_https = await client.get("/auth", headers={"Host": "timepulse.example"})
    assert missing_https.status == 403

    invalid_host = await client.get(
        "/auth",
        headers={
            "Host": "attacker.example",
            "X-Forwarded-Proto": "https",
        },
    )
    assert invalid_host.status == 403

    valid = await client.get("/auth", headers=public_headers())
    assert valid.status == 200
    assert "ورود امن به TimePulse" in await valid.text()
    assert "Content-Security-Policy" in valid.headers
    assert "frame-ancestors 'none'" in valid.headers["Content-Security-Policy"]


@pytest.mark.asyncio
async def test_exchange_sets_secure_host_only_browser_cookie(web_client):
    client, auth = web_client

    response = await client.post(
        "/api/auth/exchange",
        headers=public_headers(origin=True),
        json={"token": "valid-link"},
    )
    payload = await response.json()
    cookie = SimpleCookie()
    cookie.load(response.headers["Set-Cookie"])
    morsel = cookie[COOKIE_NAME]

    assert response.status == 200
    assert payload == {"ok": True}
    assert auth.calls == [("exchange_link", "valid-link")]
    assert morsel["secure"]
    assert morsel["httponly"]
    assert morsel["samesite"].lower() == "strict"
    assert morsel["path"] == "/"
    assert morsel["domain"] == ""


@pytest.mark.asyncio
async def test_browser_state_requires_cookie_and_returns_only_current_step(web_client):
    client, auth = web_client
    headers = public_headers(origin=True)

    missing_cookie = await client.post("/api/auth/state", headers=headers, json={})
    assert missing_cookie.status == 401

    response = await client.post(
        "/api/auth/state",
        headers={**headers, **browser_cookie_header()},
        json={},
    )
    payload = await response.json()

    assert response.status == 200
    assert payload == {"ok": True, "state": "code"}
    assert auth.calls[-1] == ("browser_state", "browser-cookie")


@pytest.mark.asyncio
async def test_code_and_password_routes_translate_states_and_clear_cookie(web_client):
    client, auth = web_client
    headers = {**public_headers(origin=True), **browser_cookie_header()}

    code_response = await client.post(
        "/api/auth/code",
        headers=headers,
        json={"code": "1234"},
    )
    code_payload = await code_response.json()

    assert code_response.status == 200
    assert code_payload == {"ok": True, "state": "password"}
    assert auth.calls[-1] == ("submit_code", "browser-cookie", "1234")

    password_response = await client.post(
        "/api/auth/password",
        headers=headers,
        json={"password": "two-factor-secret"},
    )
    password_payload = await password_response.json()

    assert password_response.status == 200
    assert password_payload == {"ok": True, "state": "completed"}
    assert auth.calls[-1] == ("submit_password", "browser-cookie", "two-factor-secret")
    assert "Max-Age=0" in password_response.headers["Set-Cookie"]


@pytest.mark.asyncio
async def test_finalize_route_retries_pending_completion_and_clears_cookie(web_client):
    client, auth = web_client
    response = await client.post(
        "/api/auth/finalize",
        headers={**public_headers(origin=True), **browser_cookie_header()},
        json={},
    )

    assert response.status == 200
    assert await response.json() == {"ok": True, "state": "completed"}
    assert auth.calls == [("retry_finalize", "browser-cookie")]
    assert "Max-Age=0" in response.headers["Set-Cookie"]


@pytest.mark.asyncio
async def test_api_rejects_cross_origin_and_non_json_requests(web_client):
    client, auth = web_client

    cross_origin = await client.post(
        "/api/auth/exchange",
        headers={
            "Host": "timepulse.example",
            "X-Forwarded-Proto": "https",
            "Origin": "https://attacker.example",
        },
        json={"token": "valid-link"},
    )
    assert cross_origin.status == 403

    non_json = await client.post(
        "/api/auth/exchange",
        headers={
            **public_headers(origin=True),
            "Content-Type": "text/plain",
        },
        data="token=valid-link",
    )
    assert non_json.status == 415
    assert auth.calls == []


@pytest.mark.asyncio
async def test_consumed_or_invalid_link_does_not_set_a_browser_cookie(web_client):
    client, _ = web_client

    response = await client.post(
        "/api/auth/exchange",
        headers=public_headers(origin=True),
        json={"token": "invalid-link"},
    )

    assert response.status == 400
    assert await response.json() == {
        "ok": False,
        "message": "لینک نامعتبر، مصرف‌شده یا منقضی شده است.",
    }
    assert "Set-Cookie" not in response.headers


def test_browser_page_does_not_request_auth_secrets_in_telegram_chat():
    assert "autocomplete=" in AUTH_HTML
    assert "sessionStorage" not in AUTH_HTML
    assert "localStorage" not in AUTH_HTML
