"""Copy the library from one database to another (e.g. local SQLite -> hosted Postgres).

The target must already be migrated to the same revision and hold no user data.
Short-lived rows (copies of Spotify data, pending Spotify logins, sign-in sessions and
failures) and the
encrypted Spotify token are not copied: the token is encrypted with a per-install
key, so Spotify is connected again on the new deployment.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine, Integer, Table, func, insert, select, text
from sqlalchemy.engine import Connection

import music_taste.database.models  # noqa: F401  (registers tables)
from music_taste.database import Base

SKIPPED_TABLES = frozenset(
    {"spotify_cache", "oauth_pending", "login_sessions", "login_failures", "spotify_tokens"}
)
BATCH_SIZE = 500


class CopyError(RuntimeError):
    pass


@dataclass(frozen=True)
class CopySummary:
    rows: dict[str, int]


def copy_database(source: Engine, target: Engine) -> CopySummary:
    tables = [t for t in Base.metadata.sorted_tables if t.name not in SKIPPED_TABLES]
    with source.connect() as src, target.begin() as dst:
        _check_same_revision(src, dst)
        non_empty = [t.name for t in tables if _count(dst, t)]
        if non_empty:
            raise CopyError(f"target already has data in: {', '.join(non_empty)}")
        copied = {table.name: _copy_table(src, dst, table) for table in tables}
        if dst.dialect.name == "postgresql":
            for table in tables:
                _reset_sequence(dst, table)
    return CopySummary(rows=copied)


def _check_same_revision(src: Connection, dst: Connection) -> None:
    query = text("SELECT version_num FROM alembic_version")
    try:
        source_rev = src.scalar(query)
        target_rev = dst.scalar(query)
    except Exception as e:  # missing alembic_version table
        raise CopyError("both databases must be migrated first (`music-taste migrate`)") from e
    if source_rev != target_rev:
        raise CopyError(
            f"schema revisions differ (source {source_rev}, target {target_rev}); "
            "migrate both to head first"
        )


def _count(conn: Connection, table: Table) -> int:
    return conn.scalar(select(func.count()).select_from(table)) or 0


def _copy_table(src: Connection, dst: Connection, table: Table) -> int:
    total = 0
    # Oldest first: a hypothesis may point to an earlier row of its own table.
    result = src.execute(select(table).order_by(*table.primary_key.columns)).mappings()
    while batch := result.fetchmany(BATCH_SIZE):
        dst.execute(insert(table), [dict(row) for row in batch])
        total += len(batch)
    return total


def _reset_sequence(dst: Connection, table: Table) -> None:
    """Explicit ids were inserted, so move each serial sequence past the largest one."""
    pk = list(table.primary_key.columns)
    if len(pk) != 1 or not isinstance(pk[0].type, Integer) or pk[0].autoincrement is False:
        return
    column = pk[0].name
    dst.execute(
        text(
            f"SELECT setval(pg_get_serial_sequence(:table, :column), "  # noqa: S608
            f"COALESCE((SELECT MAX({column}) FROM {table.name}), 1), "
            f"(SELECT MAX({column}) FROM {table.name}) IS NOT NULL)"
        ),
        {"table": table.name, "column": column},
    )
