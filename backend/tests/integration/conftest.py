from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from music_taste.api import create_app
from music_taste.api.deps import get_engine, require_login
from music_taste.config import get_settings
from music_taste.database.migrate import upgrade_to_head
from music_taste.security import hash_password
from tests.conftest import postgres_test_url, reset_postgres

API_PASSWORD = "a long test password"


@lru_cache
def api_password_hash() -> str:
    return hash_password(API_PASSWORD)


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """The web API on a fresh database (SQLite, or the test Postgres), not signed in."""
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_USERNAME", "shim")
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_PASSWORD_HASH", api_password_hash())
    monkeypatch.setenv("MUSIC_TASTE_COOKIE_SECURE", "false")  # TestClient talks plain http
    if (pg_url := postgres_test_url()) is not None:
        reset_postgres(pg_url)
        monkeypatch.setenv("MUSIC_TASTE_DATABASE_URL", pg_url)
        monkeypatch.setenv("MUSIC_TASTE_SECRET_KEY", "test-secret-key-" + "x" * 32)
    get_settings.cache_clear()
    get_engine.cache_clear()
    upgrade_to_head(get_settings().resolved_database_url)  # done by the deploy, not the app

    app = create_app()

    @app.get("/api/private", dependencies=[Depends(require_login)])
    def private() -> dict[str, bool]:
        return {"ok": True}

    with TestClient(app) as c:
        yield c
    get_engine().dispose()
    get_engine.cache_clear()


@pytest.fixture
def api(client: TestClient) -> TestClient:
    """Signed in."""
    response = client.post("/api/auth/login", json={"username": "shim", "password": API_PASSWORD})
    assert response.status_code == 204
    return client
