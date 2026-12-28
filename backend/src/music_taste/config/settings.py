"""Application settings loaded from environment variables and `.env`.

Every external integration is optional. Missing credentials disable the
feature instead of failing at startup.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AliasChoices, BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1"})


class AnalysisThresholds(BaseModel):
    """Decision rules for the analysis and hypothesis verdicts.

    Shown in the UI so the user can see how a verdict was reached.
    """

    min_group_size: int = Field(default=5, ge=1)
    confidence_level: float = Field(default=0.95, gt=0, lt=1)
    practical_zero: float = Field(default=0.1, ge=0)
    bootstrap_samples: int = Field(default=2000, ge=100)
    random_seed: int = 42
    # Taste drift splits first ratings, in chronological order, into windows of this size.
    drift_window_size: int = Field(default=10, ge=2)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MUSIC_TASTE_",
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    data_dir: Path = Path("data")
    # Hosting providers (Vercel + Neon, Supabase, ...) set DATABASE_URL or POSTGRES_URL.
    database_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("MUSIC_TASTE_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL"),
    )
    # Vercel sets VERCEL=1 during builds and in functions. There the file system does not
    # keep files, so the app needs a hosted database and never falls back to SQLite.
    on_vercel: bool = Field(default=False, validation_alias="VERCEL")
    # None: migrate on startup only for the local SQLite file. A hosted database is
    # migrated once per deploy with `music-taste migrate`.
    auto_migrate: bool | None = None

    # Encrypts the Spotify token stored in the database. Required with a hosted
    # database; for local SQLite a key file is generated under data/secrets.
    secret_key: SecretStr | None = None

    # Single-user login for the web API. Create the hash with `music-taste hash-password`.
    login_username: str | None = None
    login_password_hash: SecretStr | None = None
    session_ttl_hours: int = Field(default=24 * 14, ge=1)
    # Browsers drop Secure cookies on plain http, so local API development sets this to false.
    cookie_secure: bool = True

    spotify_client_id: str | None = None
    spotify_redirect_uri: str = "http://127.0.0.1:3000/api/spotify/callback"

    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None

    log_level: str = "INFO"
    # Calendar months for the monthly view are counted in this time zone.
    timezone: str = "Asia/Tokyo"
    # Where the browser lands after the Spotify login on the web app (a same-site path).
    spotify_return_path: str = "/spotify"

    thresholds: AnalysisThresholds = AnalysisThresholds()

    @field_validator("spotify_redirect_uri")
    @classmethod
    def _check_redirect_uri(cls, value: str) -> str:
        # Spotify accepts only https, or http on a loopback address.
        parts = urlsplit(value)
        if parts.scheme == "https" and parts.netloc:
            return value
        if parts.scheme == "http" and parts.hostname in LOOPBACK_HOSTS:
            return value
        raise ValueError(
            "spotify_redirect_uri must be https, or http on 127.0.0.1 / [::1] (Spotify's rule)"
        )

    @field_validator("timezone")
    @classmethod
    def _check_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"unknown time zone: {value}") from None
        return value

    @field_validator("spotify_return_path")
    @classmethod
    def _check_return_path(cls, value: str) -> str:
        # A path on this site only, so the callback can never redirect elsewhere.
        if not value.startswith("/") or value.startswith("//") or "\\" in value:
            raise ValueError("spotify_return_path must be a path such as /spotify")
        return value

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return normalize_database_url(self.database_url)
        return f"sqlite:///{self.data_dir / 'app.db'}"

    @property
    def uses_sqlite(self) -> bool:
        return self.resolved_database_url.startswith("sqlite")

    @property
    def database_missing(self) -> bool:
        """True on Vercel before a hosted database (DATABASE_URL) is connected."""
        return self.on_vercel and self.uses_sqlite

    @property
    def should_auto_migrate(self) -> bool:
        return self.uses_sqlite if self.auto_migrate is None else self.auto_migrate

    @property
    def secrets_dir(self) -> Path:
        return self.data_dir / "secrets"

    @property
    def legacy_spotify_token_path(self) -> Path:
        """Where versions before the database token store kept the token."""
        return self.secrets_dir / "spotify_token.json"

    @property
    def generated_secret_key_path(self) -> Path:
        return self.secrets_dir / "secret_key"

    @property
    def login_enabled(self) -> bool:
        return bool(self.login_username) and self.login_password_hash is not None

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def spotify_enabled(self) -> bool:
        return bool(self.spotify_client_id)

    @property
    def gemini_enabled(self) -> bool:
        return self.gemini_api_key is not None and bool(self.gemini_model)


def normalize_database_url(url: str) -> str:
    """Point bare Postgres URLs at the psycopg 3 driver (SQLAlchemy defaults to psycopg2)."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
