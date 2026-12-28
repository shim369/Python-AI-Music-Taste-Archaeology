from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import inspect

from music_taste.api.deps import get_engine
from music_taste.config import get_settings


@pytest.fixture
def fresh_engine_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield tmp_path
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
