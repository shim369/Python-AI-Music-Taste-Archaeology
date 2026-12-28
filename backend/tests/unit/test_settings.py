from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from music_taste.config import AnalysisThresholds, Settings


def test_defaults_run_without_any_credentials() -> None:
    settings = Settings()

    assert settings.spotify_enabled is False
    assert settings.gemini_enabled is False
    assert settings.spotify_redirect_uri == "http://127.0.0.1:3000/api/spotify/callback"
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


@pytest.mark.parametrize("name", ["MUSIC_TASTE_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"])
def test_hosting_database_variables_are_read(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setenv(name, "postgres://u:p@db.example.com/music?sslmode=require")

    settings = Settings()

    assert settings.resolved_database_url == (
        "postgresql+psycopg://u:p@db.example.com/music?sslmode=require"
    )
    assert settings.uses_sqlite is False


def test_app_specific_database_variable_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@other/db")
    monkeypatch.setenv("MUSIC_TASTE_DATABASE_URL", "postgresql://u@mine/db")

    assert Settings().resolved_database_url == "postgresql+psycopg://u@mine/db"


def test_explicit_driver_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u@h/db")

    assert Settings().resolved_database_url == "postgresql+psycopg://u@h/db"


def test_migrations_run_on_startup_only_for_sqlite_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings().should_auto_migrate is True

    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/db")
    assert Settings().should_auto_migrate is False

    monkeypatch.setenv("MUSIC_TASTE_AUTO_MIGRATE", "true")
    assert Settings().should_auto_migrate is True


@pytest.mark.parametrize(
    "uri",
    [
        "https://music.example.vercel.app/api/spotify/callback",
        "http://127.0.0.1:8501/",
        "http://[::1]:3000/callback",
    ],
)
def test_redirect_uri_accepts_spotify_allowed_forms(
    monkeypatch: pytest.MonkeyPatch, uri: str
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_REDIRECT_URI", uri)

    assert Settings().spotify_redirect_uri == uri


@pytest.mark.parametrize(
    "uri", ["http://localhost:8501/", "http://music.example.com/callback", "ftp://x", "nonsense"]
)
def test_redirect_uri_rejects_forms_spotify_refuses(
    monkeypatch: pytest.MonkeyPatch, uri: str
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_SPOTIFY_REDIRECT_URI", uri)

    with pytest.raises(ValidationError):
        Settings()


def test_login_needs_user_name_and_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    assert Settings().login_enabled is False
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_USERNAME", "shim")
    assert Settings().login_enabled is False
    monkeypatch.setenv("MUSIC_TASTE_LOGIN_PASSWORD_HASH", "scrypt$1$1$1$a$b")
    assert Settings().login_enabled is True


def test_vercel_without_a_database_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VERCEL", "1")
    assert Settings().database_missing

    monkeypatch.setenv("DATABASE_URL", "postgres://u:p@host/db")
    assert not Settings().database_missing


def test_local_sqlite_is_not_missing() -> None:
    assert not Settings().database_missing
