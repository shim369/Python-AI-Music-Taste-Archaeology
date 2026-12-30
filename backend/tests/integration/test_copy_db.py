from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from music_taste import cli
from music_taste.cli import main
from music_taste.database import build_engine, build_session_factory, session_scope
from music_taste.database.copy import CopyError, copy_database
from music_taste.database.migrate import upgrade_to_head
from music_taste.database.models import RatingEvent, Tag, Track, Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.library import LibraryService


def migrated(url: str) -> Engine:
    upgrade_to_head(url)
    return build_engine(url)


@pytest.fixture
def source_url(tmp_path: Path) -> Iterator[str]:
    url = f"sqlite:///{tmp_path / 'source.db'}"
    eng = migrated(url)
    with session_scope(build_session_factory(eng)) as session:
        library = LibraryService(session)
        added = library.add_manual_track(ManualTrackInput(title="曲A", artists=["歌手A"]))
        library.rate_track(added.track.id, RatingInput(verdict=Verdict.LIKE, score=5))
        library.create_tag(TagInput(name="疾走感"))
    eng.dispose()
    yield url


def counts(eng: Engine) -> tuple[int, int, int]:
    with Session(eng) as s:
        return tuple(  # type: ignore[return-value]
            s.scalar(select(func.count()).select_from(model)) or 0
            for model in (Track, RatingEvent, Tag)
        )


def check_copy(source_url: str, target_url: str) -> None:
    source, target = build_engine(source_url), migrated(target_url)
    try:
        summary = copy_database(source, target)

        assert summary.rows["tracks"] == 1
        assert counts(target) == counts(source)
        # Sequences continue after the copied ids.
        with session_scope(build_session_factory(target)) as session:
            new = LibraryService(session).add_manual_track(
                ManualTrackInput(title="新しい曲", artists=["誰か"])
            )
            assert new.track.id == 2
        with pytest.raises(CopyError, match="already has data"):
            copy_database(source, target)
    finally:
        source.dispose()
        target.dispose()


def test_copy_into_an_empty_sqlite_database(source_url: str, tmp_path: Path) -> None:
    check_copy(source_url, f"sqlite:///{tmp_path / 'target.db'}")


def test_copy_into_postgres(source_url: str, postgres_url: str) -> None:
    check_copy(source_url, postgres_url)


def test_target_must_be_at_the_same_revision(source_url: str, tmp_path: Path) -> None:
    target = build_engine(f"sqlite:///{tmp_path / 'blank.db'}")
    source = build_engine(source_url)
    try:
        with pytest.raises(CopyError, match="migrated"):
            copy_database(source, target)
    finally:
        source.dispose()
        target.dispose()


def test_cli_migrates_the_target_and_copies(
    source_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target_url = f"sqlite:///{tmp_path / 'cli-target.db'}"

    assert main(["copy-db", "--source", source_url, "--target", target_url]) == 0

    assert "tracks: 1" in capsys.readouterr().out


def test_cli_migrate_uses_the_configured_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = f"sqlite:///{tmp_path / 'deploy.db'}"
    monkeypatch.setenv("DATABASE_URL", url)

    assert main(["migrate"]) == 0

    eng = build_engine(url)
    try:
        assert counts(eng) == (0, 0, 0)
    finally:
        eng.dispose()


def test_cli_hosted_migrate_skips_without_a_hosted_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # The first Vercel import runs before Postgres is connected; the build must not fail.
    monkeypatch.setenv("MUSIC_TASTE_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("VERCEL_ENV", "production")

    assert main(["migrate", "--hosted"]) == 0

    assert "DATABASE_URL" in capsys.readouterr().err
    assert not (tmp_path / "app.db").exists()


@pytest.mark.parametrize(("environment", "exit_code"), [("preview", 0), (None, 1), ("", 1)])
def test_cli_hosted_migrate_touches_the_database_only_in_production(
    environment: str | None, exit_code: int, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A preview may hold the production connection string, and a migration can delete data.
    database = tmp_path / "production.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database}")
    monkeypatch.setattr(cli, "upgrade_to_head", lambda url: pytest.fail("migrated"))
    if environment is not None:
        monkeypatch.setenv("VERCEL_ENV", environment)

    assert main(["migrate", "--hosted"]) == exit_code

    assert not database.exists()


def test_cli_hosted_migrate_runs_on_postgres(
    postgres_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    monkeypatch.setenv("VERCEL_ENV", "production")

    assert main(["migrate", "--hosted"]) == 0
