from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from music_taste.config import AnalysisThresholds, Settings


def test_defaults_run_without_any_credentials() -> None:
    settings = Settings()

    assert settings.spotify_enabled is False
    assert settings.gemini_enabled is False
    assert settings.spotify_redirect_uri == "http://127.0.0.1:8501/"
    assert settings.resolved_database_url == f"sqlite:///{Path('data') / 'app.db'}"


def test_environment_variables_are_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_CLIENT_ID", "client-123")
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", "/srv/music")

    settings = Settings()

    assert settings.spotify_enabled is True
    assert settings.resolved_database_url == "sqlite:////srv/music/app.db"


def test_env_file_is_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".env").write_text("MUSIC_TASTE_GEMINI_MODEL=some-model\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert Settings().gemini_model == "some-model"


def test_explicit_database_url_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_DATABASE_URL", "sqlite://")

    assert Settings().resolved_database_url == "sqlite://"


@pytest.mark.parametrize(
    ("api_key", "model", "enabled"),
    [
        (None, None, False),
        ("key", None, False),  # no hard-coded fallback model
        (None, "some-model", False),
        ("key", "some-model", True),
    ],
)
def test_gemini_requires_both_key_and_model(
    monkeypatch: pytest.MonkeyPatch, api_key: str | None, model: str | None, enabled: bool
) -> None:
    if api_key:
        monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", api_key)
    if model:
        monkeypatch.setenv("MUSIC_TASTE_GEMINI_MODEL", model)

    assert Settings().gemini_enabled is enabled


def test_api_key_is_not_exposed_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", "super-secret-value")

    settings = Settings()

    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings.model_dump())
    assert settings.gemini_api_key is not None
    assert settings.gemini_api_key.get_secret_value() == "super-secret-value"


def test_thresholds_can_be_overridden(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MUSIC_TASTE_THRESHOLDS__MIN_GROUP_SIZE", "8")

    assert Settings().thresholds.min_group_size == 8


def test_invalid_thresholds_are_rejected() -> None:
    with pytest.raises(ValidationError):
        AnalysisThresholds(confidence_level=1.5)
