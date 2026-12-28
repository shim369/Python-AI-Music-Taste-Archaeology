from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from music_taste.api.deps import SESSION_COOKIE
from music_taste.config import get_settings
from music_taste.security.login import MAX_FAILURES
from tests.integration.conftest import API_PASSWORD

PASSWORD = API_PASSWORD


def sign_in(client: TestClient, password: str = PASSWORD) -> int:
    response = client.post("/api/auth/login", json={"username": "shim", "password": password})
    return int(response.status_code)


def test_health_is_public(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_private_routes_need_a_session(client: TestClient) -> None:
    assert client.get("/api/private").status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_sign_in_sets_a_protected_cookie(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"username": "shim", "password": PASSWORD})

    assert response.status_code == 204
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower()
    assert client.get("/api/private").json() == {"ok": True}
    assert client.get("/api/auth/me").json() == {"username": "shim"}


def test_cookie_is_secure_by_default(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MUSIC_TASTE_COOKIE_SECURE")
    get_settings.cache_clear()

    response = client.post("/api/auth/login", json={"username": "shim", "password": PASSWORD})

    assert "Secure" in response.headers["set-cookie"]


def test_wrong_password(client: TestClient) -> None:
    assert sign_in(client, "wrong") == 401
    assert client.get("/api/private").status_code == 401


def test_logout_ends_the_session(client: TestClient) -> None:
    sign_in(client)
    old_cookie = client.cookies.get(SESSION_COOKIE)

    assert client.post("/api/auth/logout").status_code == 204

    assert client.get("/api/private").status_code == 401
    # Replaying the old cookie no longer works either.
    client.cookies.set(SESSION_COOKIE, old_cookie or "")
    assert client.get("/api/private").status_code == 401


def test_failures_are_kept_across_requests_and_lock_sign_in(client: TestClient) -> None:
    for _ in range(MAX_FAILURES):
        assert sign_in(client, "wrong") == 401

    response = client.post("/api/auth/login", json={"username": "shim", "password": PASSWORD})

    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_login_not_configured(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MUSIC_TASTE_LOGIN_PASSWORD_HASH")
    get_settings.cache_clear()

    assert sign_in(client) == 503
    assert client.get("/api/private").status_code == 401
