"""Command line tools: `music-taste migrate | copy-db | hash-password`."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from music_taste.config import get_settings
from music_taste.config.settings import normalize_database_url
from music_taste.database import build_engine
from music_taste.database.copy import CopyError, copy_database
from music_taste.database.migrate import upgrade_to_head
from music_taste.security import hash_password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="music-taste")
    commands = parser.add_subparsers(dest="command", required=True)

    migrate = commands.add_parser(
        "migrate", help="apply database migrations (run once per deploy for a hosted database)"
    )
    migrate.add_argument(
        "--hosted",
        action="store_true",
        help="for the Vercel build: only a production deployment migrates, and without a "
        "hosted database it skips instead of creating a local SQLite file",
    )

    copy = commands.add_parser("copy-db", help="copy the library into another, empty database")
    copy.add_argument("--source", required=True, help="e.g. sqlite:///data/app.db")
    copy.add_argument(
        "--target",
        help="destination URL; defaults to the configured database (DATABASE_URL)",
    )

    commands.add_parser("hash-password", help="print a hash for MUSIC_TASTE_LOGIN_PASSWORD_HASH")

    args = parser.parse_args(argv)
    if args.command == "migrate":
        return _migrate(hosted=args.hosted)
    if args.command == "copy-db":
        return _copy_db(args.source, args.target)
    return _hash_password()


def _migrate(*, hosted: bool) -> int:
    if hosted:
        # A preview may hold the connection string of the production database. Migrations can
        # delete data, so they wait for the merge.
        environment = os.environ.get("VERCEL_ENV")
        if not environment:
            print(
                "ERROR: VERCEL_ENV is not set, so this may be a preview of the production "
                "database. Turn on 'Automatically expose System Environment Variables' in the "
                "project's environment variable settings and redeploy.",
                file=sys.stderr,
            )
            return 1
        if environment != "production":
            print(f"skipped database migrations: this is a {environment} deployment")
            return 0
    settings = get_settings()
    if hosted and settings.uses_sqlite:
        # Do not fail the build: the first import of the project usually runs before the
        # database is connected. The API answers 503 until DATABASE_URL is set and the
        # project is deployed again, which then runs the migrations.
        print(
            "WARNING: skipped database migrations because no hosted database is set. "
            "Connect Postgres (DATABASE_URL or MUSIC_TASTE_DATABASE_URL) and redeploy.",
            file=sys.stderr,
        )
        return 0
    upgrade_to_head(settings.resolved_database_url)
    print("database is at the latest revision")
    return 0


def _copy_db(source_url: str, target_url: str | None) -> int:
    source_url = normalize_database_url(source_url)
    target_url = normalize_database_url(target_url or get_settings().resolved_database_url)
    if source_url == target_url:
        print("source and target are the same database", file=sys.stderr)
        return 2
    # Both sides must be at the same revision. This also removes names from Spotify that an
    # older version stored in the source.
    upgrade_to_head(source_url)
    upgrade_to_head(target_url)
    source, target = build_engine(source_url), build_engine(target_url)
    try:
        summary = copy_database(source, target)
    except CopyError as e:
        print(f"copy failed: {e}", file=sys.stderr)
        return 1
    finally:
        source.dispose()
        target.dispose()
    for table, rows in summary.rows.items():
        print(f"{table}: {rows}")
    return 0


def _hash_password() -> int:
    password = getpass.getpass("Password: ")
    if len(password) < 12:
        print("use at least 12 characters", file=sys.stderr)
        return 2
    if getpass.getpass("Again: ") != password:
        print("passwords do not match", file=sys.stderr)
        return 2
    print(hash_password(password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
