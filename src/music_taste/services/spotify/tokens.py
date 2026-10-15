"""Persistence of the Spotify OAuth token, kept outside the database (design §1.4).

The file is created with mode 600 and replaced atomically so that a crash mid-write
never leaves a truncated token behind. Its contents are never logged.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from music_taste.schemas.spotify import StoredToken


class TokenStore(Protocol):
    def load(self) -> StoredToken | None: ...

    def save(self, token: StoredToken) -> None: ...

    def clear(self) -> None: ...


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
