from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

# src/music_taste/database/migrate.py -> backend/ (holds alembic.ini and migrations/).
# Fall back to the working directory when the package runs from an installed copy.
_SOURCE_ROOT = Path(__file__).resolve().parents[3]
PROJECT_ROOT = _SOURCE_ROOT if (_SOURCE_ROOT / "alembic.ini").is_file() else Path.cwd()


def alembic_config(database_url: str) -> Config:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", database_url)
    # Do not let alembic.ini reconfigure the host application's logging.
    config.attributes["configure_logger"] = False
    return config


def upgrade_to_head(database_url: str) -> None:
    command.upgrade(alembic_config(database_url), "head")
