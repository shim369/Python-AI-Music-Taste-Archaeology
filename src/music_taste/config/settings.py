"""Application settings loaded from environment variables and `.env`.

Every external integration is optional. Missing credentials disable the
feature instead of failing at startup.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    database_url: str | None = None

    spotify_client_id: str | None = None
    spotify_redirect_uri: str = "http://127.0.0.1:8501/"

    gemini_api_key: SecretStr | None = None
    gemini_model: str | None = None

    log_level: str = "INFO"

    thresholds: AnalysisThresholds = AnalysisThresholds()

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.data_dir / 'app.db'}"

    @property
    def secrets_dir(self) -> Path:
        return self.data_dir / "secrets"

    @property
    def spotify_token_path(self) -> Path:
        return self.secrets_dir / "spotify_token.json"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def spotify_enabled(self) -> bool:
        return bool(self.spotify_client_id)

    @property
    def gemini_enabled(self) -> bool:
        return self.gemini_api_key is not None and bool(self.gemini_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
