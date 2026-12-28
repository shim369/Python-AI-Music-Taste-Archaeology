"""The app's secret key, used to encrypt the Spotify token stored in the database.

A hosted deployment sets MUSIC_TASTE_SECRET_KEY. For the local SQLite setup a random
key is generated once and kept in data/secrets/secret_key (mode 600), so the app
still runs without any configuration.
"""

from __future__ import annotations

import contextlib
import os
import secrets

from music_taste.config import Settings

MIN_SECRET_KEY_LENGTH = 32


class MissingSecretKeyError(RuntimeError):
    def __init__(self) -> None:
        super().__init__(
            "MUSIC_TASTE_SECRET_KEY is required with a hosted database "
            f"(at least {MIN_SECRET_KEY_LENGTH} characters, e.g. `openssl rand -base64 48`)."
        )


def resolve_secret_key(settings: Settings) -> bytes:
    if settings.secret_key is not None:
        key = settings.secret_key.get_secret_value()
        if len(key) < MIN_SECRET_KEY_LENGTH:
            raise MissingSecretKeyError()
        return key.encode("utf-8")
    if not settings.uses_sqlite:
        raise MissingSecretKeyError()
    return _local_key(settings)


def _local_key(settings: Settings) -> bytes:
    path = settings.generated_secret_key_path
    with contextlib.suppress(FileNotFoundError):
        return path.read_bytes().strip()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = secrets.token_urlsafe(48).encode("ascii")
    try:
        # O_EXCL: if two processes race, the second one reads the first one's key.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return path.read_bytes().strip()
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key
