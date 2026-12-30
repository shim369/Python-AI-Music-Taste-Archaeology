"""What to listen to next."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.config import Settings
from music_taste.database.models import Verdict
from music_taste.services.next.service import NextPage, NextService, NextSong
from music_taste.services.spotify.client import SpotifyClient
from music_taste.services.spotify.factory import open_spotify

router = APIRouter(
    prefix="/api/next", tags=["next"], dependencies=[Depends(require_login), Depends(song_names)]
)

SpotifyId = Annotated[str, Path(max_length=64, pattern=r"^[A-Za-z0-9]+$")]


class NextResponse(NextPage):
    # Gemini can be asked for hypotheses, which become further stations.
    gemini: bool


class Answer(BaseModel):
    # None takes the verdict back.
    verdict: Literal[Verdict.LIKE, Verdict.DISLIKE] | None


@contextmanager
def _spotify(settings: Settings, session: Session) -> Iterator[SpotifyClient | None]:
    """None while Spotify is not set up or not connected: the page then uses the library."""
    if not settings.spotify_enabled:
        yield None
        return
    with open_spotify(settings, session) as spotify:
        yield spotify.client if spotify.auth.is_connected() else None


@router.get("")
def next_songs(
    session: SessionDep,
    settings: SettingsDep,
    station: Annotated[str | None, Query(max_length=20)] = None,
    seen: Annotated[list[str] | None, Query(max_length=300)] = None,
) -> NextResponse:
    service = NextService(session, settings.thresholds, settings.zone)
    with _spotify(settings, session) as client:
        page = service.page(client, station=station, seen=seen or ())
    return NextResponse(**dict(page), gemini=settings.gemini_enabled)


@router.put("/{spotify_id}")
def answer(
    spotify_id: SpotifyId, data: Answer, session: SessionDep, settings: SettingsDep
) -> NextSong:
    service = NextService(session, settings.thresholds, settings.zone)
    with _spotify(settings, session) as client:
        return service.answer(client, spotify_id, data.verdict)
