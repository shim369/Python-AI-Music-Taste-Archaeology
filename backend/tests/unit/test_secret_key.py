from __future__ import annotations

import stat
from pathlib import Path

import pytest

from music_taste.config import Settings
from music_taste.security import MissingSecretKeyError, resolve_secret_key


def test_configured_key_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SECRET_KEY", "k" * 40)

    assert resolve_secret_key(Settings()) == b"k" * 40


def test_short_key_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SECRET_KEY", "short")

    with pytest.raises(MissingSecretKeyError):
        resolve_secret_key(Settings())


def test_hosted_database_requires_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/db")

    with pytest.raises(MissingSecretKeyError):
        resolve_secret_key(Settings())


def test_local_sqlite_generates_and_reuses_a_private_key_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    settings = Settings()

    first = resolve_secret_key(settings)

    assert len(first) >= 32
    assert resolve_secret_key(settings) == first
    path = settings.generated_secret_key_path
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
