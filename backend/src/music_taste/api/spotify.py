"""Spotify login (PKCE), search, library import and disconnect.

The login runs entirely on the server: `/login` returns Spotify's consent URL and
Spotify sends the browser back to `/callback` (MUSIC_TASTE_SPOTIFY_REDIRECT_URI), which
finishes the login and redirects to MUSIC_TASTE_SPOTIFY_RETURN_PATH with
`?spotify=connected` or `?spotify=error&reason=...`.
"""

from __future__ import annotations

from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from music_taste.api.deps import (
    SessionDep,
    SettingsDep,
    get_engine,
    read_names,
    require_login,
    song_names,
)
from music_taste.api.errors import error_response
from music_taste.config import Settings
from music_taste.database import build_session_factory, session_scope
from music_taste.database.models import Track, TrackOriginKind, TrackRating
from music_taste.schemas.spotify import SpotifyPlaylist, SpotifyTrack
from music_taste.services.spotify.client import SEARCH_LIMIT_MAX
from music_taste.services.spotify.copies import count_copies
from music_taste.services.spotify.disconnect import (
    DisconnectPreview,
    DisconnectSummary,
    disconnect_spotify,
    preview_disconnect,
)
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyError,
    SpotifyLoginError,
    SpotifyResponseError,
    SpotifyUnavailableError,
)
from music_taste.services.spotify.factory import open_spotify, token_store
from music_taste.services.spotify.importer import (
    LIBRARY_SOURCES,
    ImportSummary,
    SpotifyImporter,
    fetch_library_source,
)
from music_taste.services.spotify.pkce import PLAYLIST_SCOPES

router = APIRouter(prefix="/api/spotify", tags=["spotify"], dependencies=[Depends(require_login)])

SAVED_MAX_LIMIT = 2000
# Shown wherever Spotify metadata is displayed (Spotify Developer Terms).
ATTRIBUTION = "楽曲情報: Spotify"


class SpotifyStatus(BaseModel):
    configured: bool
    connected: bool
    display_name: str | None
    playlist_ready: bool = False
    # Songs from Spotify, how many of them have a name today, and why the others do not.
    songs: int = 0
    songs_named: int = 0
    names_error: str | None = None
    attribution: str = ATTRIBUTION


class LoginStart(BaseModel):
    authorize_url: str


class SearchItem(BaseModel):
    spotify_id: str
    name: str
    artists: list[str]
    album: str | None
    image_url: str | None
    spotify_url: str | None
    in_library: bool


class SearchResult(BaseModel):
    total: int
    offset: int
    limit: int
    items: list[SearchItem]
    attribution: str = ATTRIBUTION


class AddFromSpotify(BaseModel):
    spotify_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9]+$")


class ImportRequest(BaseModel):
    sources: list[TrackOriginKind] = Field(min_length=1, max_length=len(LIBRARY_SOURCES))
    saved_max: int = Field(default=200, ge=1, le=SAVED_MAX_LIMIT)


class SourceResult(BaseModel):
    source: TrackOriginKind
    summary: ImportSummary


class ImportError_(BaseModel):
    code: str
    detail: str


class ImportResult(BaseModel):
    results: list[SourceResult]
    # Set when a source failed; the sources before it were imported and kept.
    error: ImportError_ | None = None


class DisconnectRequest(BaseModel):
    confirm: Literal[True]


class PlaylistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scores: list[int] = Field(min_length=1, max_length=5)
    public: bool

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("プレイリスト名を入力してください。")
        return value

    @field_validator("scores")
    @classmethod
    def validate_scores(cls, value: list[int]) -> list[int]:
        if any(score < 1 or score > 5 for score in value):
            raise ValueError("星は1から5の間で選んでください。")
        return value


class PlaylistItem(BaseModel):
    id: str
    name: str
    image_url: str | None
    spotify_url: str
    public: bool | None


class PlaylistsResult(BaseModel):
    items: list[PlaylistItem]
    offset: int
    total: int
    has_next: bool


class PlaylistCreated(BaseModel):
    playlist: PlaylistItem
    added: int
    skipped: int


def _playlist_item(playlist: SpotifyPlaylist) -> PlaylistItem:
    return PlaylistItem(
        id=playlist.id,
        name=playlist.name,
        image_url=playlist.images[0].url if playlist.images else None,
        spotify_url=f"https://open.spotify.com/playlist/{playlist.id}",
        public=playlist.public,
    )


@router.get("/status")
def spotify_status(session: SessionDep, settings: SettingsDep) -> SpotifyStatus:
    if not settings.spotify_enabled:
        return SpotifyStatus(configured=False, connected=False, display_name=None)
    names_error = read_names(session, settings)
    copies = count_copies(session)
    token = token_store(settings, get_engine()).load()
    return SpotifyStatus(
        configured=True,
        connected=token is not None,
        display_name=token.display_name if token else None,
        playlist_ready=token is not None and set(PLAYLIST_SCOPES).issubset(token.scope.split()),
        songs=copies.songs,
        songs_named=copies.named,
        names_error=names_error,
    )


@router.get("/playlists")
def list_playlists(session: SessionDep, settings: SettingsDep, offset: int = 0) -> PlaylistsResult:
    with open_spotify(settings, session) as spotify:
        page = spotify.client.playlists(offset=max(0, offset))
    return PlaylistsResult(
        items=[_playlist_item(p) for p in page.items if p is not None],
        offset=page.offset,
        total=page.total,
        has_next=page.next is not None,
    )


@router.post("/playlists", response_model=None)
def create_playlist(
    data: PlaylistCreate, session: SessionDep, settings: SettingsDep
) -> PlaylistCreated | JSONResponse:
    tracks = session.scalars(
        select(Track).join(TrackRating).where(TrackRating.score.in_(data.scores)).order_by(Track.id)
    ).all()
    ids = [track.spotify_id for track in tracks if track.spotify_id]
    if not ids:
        return error_response(
            400, "no_playlist_tracks", "選択した星の曲に Spotify の曲がありません。"
        )
    with open_spotify(settings, session) as spotify:
        try:
            playlist = spotify.client.create_playlist(data.name, public=data.public)
        except (SpotifyUnavailableError, SpotifyResponseError) as exc:
            raise SpotifyUnavailableError(
                "作成結果を確認できませんでした。再試行する前に Spotify の一覧を確認してください。"
            ) from exc
        try:
            spotify.client.add_playlist_tracks(playlist.id, ids)
        except SpotifyError as exc:
            return error_response(
                502,
                "playlist_partially_created",
                f"プレイリストは作成されましたが、曲の追加を完了できませんでした。"
                "Spotify で内容を確認してください: "
                f"https://open.spotify.com/playlist/{playlist.id} "
                f"（{exc}）",
            )
    return PlaylistCreated(
        playlist=_playlist_item(playlist), added=len(ids), skipped=len(tracks) - len(ids)
    )


@router.post("/login")
def begin_login(session: SessionDep, settings: SettingsDep) -> LoginStart:
    with open_spotify(settings, session) as spotify:
        return LoginStart(authorize_url=spotify.auth.begin_login(session))


@router.get("/callback")
def callback(
    settings: SettingsDep,
    state: str | None = None,
    code: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Always redirects back to the app; the one-time code never reaches the frontend."""
    if state is None or code is None:
        reason = "cancelled" if error == "access_denied" else "failed"
        return _back_to_app(settings, spotify="error", reason=reason)
    try:
        _complete_login(settings, code=code, state=state)
    except SpotifyLoginError:
        return _back_to_app(settings, spotify="error", reason="failed")
    except SpotifyError:
        return _back_to_app(settings, spotify="error", reason="unavailable")
    _remember_account(settings)
    return _back_to_app(settings, spotify="connected")


@router.get("/search")
def search(session: SessionDep, settings: SettingsDep, q: str, offset: int = 0) -> SearchResult:
    with open_spotify(settings, session) as spotify:
        page = spotify.client.search_tracks(q[:200], offset=max(0, offset))
    known = SpotifyImporter(session).known_spotify_ids([t.id for t in page.items if t.id])
    return SearchResult(
        total=page.total,
        offset=page.offset,
        limit=SEARCH_LIMIT_MAX,
        items=[_search_item(t.id, t, known) for t in page.items if t.id],
    )


# Both compare with the songs in the library by name, hence `song_names`.
@router.post("/tracks", dependencies=[Depends(song_names)])
def add_from_spotify(
    data: AddFromSpotify, session: SessionDep, settings: SettingsDep
) -> ImportSummary:
    with open_spotify(settings, session) as spotify:
        track = spotify.client.get_track(data.spotify_id)
    return SpotifyImporter(session).import_tracks([track], TrackOriginKind.SEARCH)


@router.post("/import", response_model=None, dependencies=[Depends(song_names)])
def import_library(data: ImportRequest, settings: SettingsDep) -> ImportResult | JSONResponse:
    """Each source commits on its own, so a later failure keeps the earlier results."""
    invalid = [s for s in data.sources if s not in LIBRARY_SOURCES]
    if invalid:
        return error_response(422, "invalid_source", f"取り込み元ではありません: {invalid}")
    factory = build_session_factory(get_engine())
    results: list[SourceResult] = []
    for source in dict.fromkeys(data.sources):
        try:
            with session_scope(factory) as session, open_spotify(settings, session) as spotify:
                tracks = fetch_library_source(spotify.client, source, saved_max=data.saved_max)
                summary = SpotifyImporter(session).import_tracks(tracks, source)
        except SpotifyError as exc:
            code = (
                "spotify_login_required" if isinstance(exc, SpotifyAuthError) else "spotify_error"
            )
            return ImportResult(results=results, error=ImportError_(code=code, detail=str(exc)))
        results.append(SourceResult(source=source, summary=summary))
    return ImportResult(results=results)


@router.get("/disconnect")
def disconnect_preview(session: SessionDep) -> DisconnectPreview:
    return preview_disconnect(session)


@router.post("/disconnect")
def disconnect(
    _confirm: DisconnectRequest, session: SessionDep, settings: SettingsDep
) -> DisconnectSummary:
    """Deletes the token and every Spotify-derived track (offer the CSV export first)."""
    return disconnect_spotify(session, token_store(settings, get_engine()))


# Helpers ------------------------------------------------------------------


def _complete_login(settings: Settings, *, code: str, state: str) -> None:
    factory = build_session_factory(get_engine())
    with session_scope(factory) as session, open_spotify(settings, session) as spotify:
        spotify.auth.complete_login(session, code=code, state=state)


def _remember_account(settings: Settings) -> None:
    """Best effort: the login already succeeded even if GET /me fails."""
    factory = build_session_factory(get_engine())
    try:
        with session_scope(factory) as session, open_spotify(settings, session) as spotify:
            user = spotify.client.me()
            spotify.auth.remember_display_name(user.display_name or user.id)
    except SpotifyError:
        pass


def _back_to_app(settings: Settings, **params: str) -> RedirectResponse:
    path = settings.spotify_return_path
    separator = "&" if "?" in path else "?"
    return RedirectResponse(f"{path}{separator}{urlencode(params)}", status_code=303)


def _search_item(spotify_id: str, track: SpotifyTrack, known: set[str]) -> SearchItem:
    return SearchItem(
        spotify_id=spotify_id,
        name=track.name,
        artists=[a.name for a in track.artists],
        album=track.album.name if track.album else None,
        image_url=track.album.best_image_url(64) if track.album else None,
        spotify_url=track.spotify_url,
        in_library=spotify_id in known,
    )
