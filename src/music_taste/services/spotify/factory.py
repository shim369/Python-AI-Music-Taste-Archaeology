"""Wiring for the Spotify services; the UI opens one per user action."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import httpx
from sqlalchemy.orm import Session

from music_taste.config import Settings
from music_taste.services.spotify.auth import SpotifyAuth
from music_taste.services.spotify.client import DbResponseCache, SpotifyClient
from music_taste.services.spotify.errors import SpotifyNotConfiguredError
from music_taste.services.spotify.tokens import FileTokenStore

HTTP_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


@dataclass(frozen=True)
class SpotifyServices:
    auth: SpotifyAuth
    client: SpotifyClient


def token_store(settings: Settings) -> FileTokenStore:
    return FileTokenStore(settings.spotify_token_path)


@contextmanager
def open_spotify(settings: Settings, session: Session) -> Iterator[SpotifyServices]:
    if not settings.spotify_client_id:
        raise SpotifyNotConfiguredError()
    with httpx.Client(timeout=HTTP_TIMEOUT) as http:
        auth = SpotifyAuth(
            client_id=settings.spotify_client_id,
            redirect_uri=settings.spotify_redirect_uri,
            http=http,
            store=token_store(settings),
        )
        yield SpotifyServices(
            auth=auth, client=SpotifyClient(auth=auth, http=http, cache=DbResponseCache(session))
        )
