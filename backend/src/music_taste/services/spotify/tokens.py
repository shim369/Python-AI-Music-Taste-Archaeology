"""Persistence of the Spotify OAuth token.

`DbTokenStore` keeps it in the database, encrypted with a key derived from the app's
secret key, so that it survives on serverless hosting where local files do not.
Each write commits in its own transaction: Spotify may rotate the refresh token, and
a rolled-back import must not lose the new one. Token contents are never logged.

`FileTokenStore` is the earlier file-based store (mode 600, atomic replace). It is kept
to move an existing token into the database once.
"""

from __future__ import annotations

import base64
import contextlib
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import ValidationError
from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from music_taste.database.base import utc_now
from music_taste.database.models import SpotifyToken
from music_taste.schemas.spotify import StoredToken

_TOKEN_ROW_ID = 1
_HKDF_INFO = b"music-taste spotify token v1"


class TokenStore(Protocol):
    def load(self) -> StoredToken | None: ...

    def save(self, token: StoredToken) -> None: ...

    def clear(self) -> None: ...


class TokenCipher:
    """Fernet (AES-128-CBC + HMAC-SHA256) with a key derived from the app secret."""

    def __init__(self, secret_key: bytes) -> None:
        derived = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_HKDF_INFO).derive(
            secret_key
        )
        self._fernet = Fernet(base64.urlsafe_b64encode(derived))

    def encrypt(self, token: StoredToken) -> str:
        return self._fernet.encrypt(token.model_dump_json().encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> StoredToken | None:
        """None when the secret key changed or the row is damaged (the user logs in again)."""
        try:
            raw = self._fernet.decrypt(ciphertext.encode("ascii"))
            return StoredToken.model_validate_json(raw)
        except (InvalidToken, ValidationError, UnicodeEncodeError):
            return None


class DbTokenStore:
    """One encrypted row in `spotify_tokens`.

    With a server database every call runs in its own committed transaction. SQLite
    allows only one writer at a time, so there the caller's session (if any) is used
    instead; a separate connection would wait forever on the caller's own write lock.
    """

    def __init__(
        self, engine: Engine, cipher: TokenCipher, *, session: Session | None = None
    ) -> None:
        self._engine = engine
        self._cipher = cipher
        self._shared = session if engine.dialect.name == "sqlite" else None

    def load(self) -> StoredToken | None:
        with self._unit() as session:
            ciphertext = session.scalar(
                select(SpotifyToken.ciphertext).where(SpotifyToken.id == _TOKEN_ROW_ID)
            )
        return None if ciphertext is None else self._cipher.decrypt(ciphertext)

    def save(self, token: StoredToken) -> None:
        with self._unit() as session:
            session.execute(delete(SpotifyToken))
            session.add(
                SpotifyToken(
                    id=_TOKEN_ROW_ID,
                    ciphertext=self._cipher.encrypt(token),
                    updated_at=utc_now(),
                )
            )

    def clear(self) -> None:
        with self._unit() as session:
            session.execute(delete(SpotifyToken))

    @contextlib.contextmanager
    def _unit(self) -> Iterator[Session]:
        if self._shared is not None:
            yield self._shared
            self._shared.flush()
            return
        with Session(self._engine) as session, session.begin():
            yield session


def import_legacy_token_file(path: Path, store: TokenStore) -> bool:
    """Move a token left by the file-based store into `store`; True when one was moved."""
    legacy = FileTokenStore(path)
    token = legacy.load()
    if token is None:
        legacy.clear()  # an unreadable leftover is useless; do not keep secrets around
        return False
    if store.load() is None:
        store.save(token)
    legacy.clear()
    return True


class FileTokenStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> StoredToken | None:
        """None when there is no token or the file is unreadable (the user logs in again)."""
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        try:
            return StoredToken.model_validate_json(raw)
        except ValidationError:
            return None

    def save(self, token: StoredToken) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, tmp_name = tempfile.mkstemp(dir=self._path.parent, prefix=".token-", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                # mkstemp already creates the file as 600; this guards against unusual setups.
                os.fchmod(f.fileno(), 0o600)
                f.write(token.model_dump_json())
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self._path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()
            raise

    def clear(self) -> None:
        with contextlib.suppress(FileNotFoundError):
            self._path.unlink()


class MemoryTokenStore:
    """For tests."""

    def __init__(self, token: StoredToken | None = None) -> None:
        self.token = token

    def load(self) -> StoredToken | None:
        return self.token

    def save(self, token: StoredToken) -> None:
        self.token = token

    def clear(self) -> None:
        self.token = None
