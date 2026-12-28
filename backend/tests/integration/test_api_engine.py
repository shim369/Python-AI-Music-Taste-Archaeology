from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from music_taste.api import create_app
from music_taste.api.deps import get_engine
from music_taste.config import get_settings


@pytest.fixture
def fresh_engine_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield tmp_path
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    get_engine.cache_clear()
    get_settings.cache_clear()


def test_the_local_sqlite_file_is_migrated_on_first_use(fresh_engine_cache: Path) -> None:
    tables = inspect(get_engine()).get_table_names()

    assert "tracks" in tables
    assert "alembic_version" in tables


def test_auto_migrate_can_be_turned_off(
    fresh_engine_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_AUTO_MIGRATE", "false")
    get_settings.cache_clear()

    assert inspect(get_engine()).get_table_names() == []


def test_on_vercel_without_a_database_the_api_says_so(
    fresh_engine_cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VERCEL", "1")
    get_settings.cache_clear()

    with TestClient(create_app()) as client:
        login = client.post("/api/auth/login", json={"username": "shim", "password": "x"})
        health = client.get("/api/health")

    assert login.status_code == 503
    assert login.json()["code"] == "database_not_configured"
    assert "DATABASE_URL" in login.json()["detail"]
    assert health.status_code == 200
    assert not (fresh_engine_cache / "app.db").exists()
