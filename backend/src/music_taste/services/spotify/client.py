"""Thin httpx client for the Spotify Web API endpoints this app uses.

- 401: refresh the token and retry once
- 429: raise immediately with `Retry-After` / `QUOTA_EXCEEDED` (the UI asks the user to wait)
- GET 5xx, timeouts, network errors: retry once after a short pause
- POST network failures and 5xx are not retried because the write may have succeeded
- Only non-user-specific responses (search, single track) are cached
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any, Literal, Protocol
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session

from music_taste.database.base import utc_now
from music_taste.database.models import SpotifyCache
from music_taste.schemas.spotify import (
    PlaylistPage,
    RecentlyPlayedResponse,
    SavedTrackPage,
    SearchResponse,
    SeveralTracks,
    SpotifyPlaylist,
    SpotifyTrack,
    SpotifyUser,
    TrackPage,
)
from music_taste.services.spotify.errors import (
    SpotifyAuthError,
    SpotifyRequestError,
    SpotifyResponseError,
    SpotifyUnavailableError,
)
from music_taste.services.spotify.ratelimit import rate_limit_error

API_BASE = "https://api.spotify.com/v1"
SEARCH_LIMIT_MAX = 10  # February 2026 development-mode limit
PAGE_LIMIT_MAX = 50
SEARCH_CACHE_TTL = timedelta(days=1)
TRACK_CACHE_TTL = timedelta(days=1)
TRACKS_PER_REQUEST = 50
RETRY_DELAY_SECONDS = 1.0

TimeRange = Literal["short_term", "medium_term", "long_term"]


class AccessTokenProvider(Protocol):
    def access_token(self) -> str: ...

    def refresh(self) -> object: ...


class ResponseCache(Protocol):
    def get(self, key: str) -> dict[str, Any] | None: ...

    def put(self, key: str, value: dict[str, Any], ttl: timedelta) -> None: ...


class DbResponseCache:
    """`spotify_cache` table; expired rows are ignored and purged on write."""

    def __init__(self, session: Session, now: Callable[[], datetime] = utc_now) -> None:
        self._session = session
        self._now = now

    def get(self, key: str) -> dict[str, Any] | None:
        row = self._session.get(SpotifyCache, key)
        if row is None or row.expires_at <= self._now():
            return None
        return row.response

    def put(self, key: str, value: dict[str, Any], ttl: timedelta) -> None:
        now = self._now()
        self._session.execute(delete(SpotifyCache).where(SpotifyCache.expires_at <= now))
        self._session.merge(
            SpotifyCache(key=key, response=value, fetched_at=now, expires_at=now + ttl)
        )
        self._session.flush()


class SpotifyClient:
    def __init__(
        self,
        *,
        auth: AccessTokenProvider,
        http: httpx.Client,
        cache: ResponseCache | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._auth = auth
        self._http = http
        self._cache = cache
        self._sleep = sleep

    # Endpoints ------------------------------------------------------------

    def me(self) -> SpotifyUser:
        return _parse(SpotifyUser, self._get("/me"))

    def search_tracks(
        self, query: str, *, offset: int = 0, limit: int = SEARCH_LIMIT_MAX
    ) -> TrackPage:
        query = query.strip()
        if not query:
            return TrackPage()
        params: dict[str, str | int] = {
            "q": query,
            "type": "track",
            "limit": max(1, min(limit, SEARCH_LIMIT_MAX)),
            "offset": max(0, offset),
        }
        return _parse(
            SearchResponse, self._get("/search", params, cache_ttl=SEARCH_CACHE_TTL)
        ).tracks

    def get_track(self, track_id: str) -> SpotifyTrack:
        return _parse(SpotifyTrack, self._get(f"/tracks/{track_id}", cache_ttl=TRACK_CACHE_TTL))

    def tracks(self, track_ids: Sequence[str]) -> list[SpotifyTrack | None]:
        """Several tracks at once, in the order asked for. None: Spotify does not have it.

        The place in the list counts, not the ID: Spotify may answer with the same song
        under another ID that is available in the user's country.
        """
        if not track_ids:
            return []
        if len(track_ids) > TRACKS_PER_REQUEST:
            raise ValueError(f"at most {TRACKS_PER_REQUEST} tracks per request")
        found = _parse(SeveralTracks, self._get("/tracks", {"ids": ",".join(track_ids)})).tracks
        if len(found) != len(track_ids):
            raise SpotifyResponseError()
        return found

    def saved_tracks(self, *, max_items: int) -> list[SpotifyTrack]:
        """The user's saved tracks, newest first, paging with offset up to `max_items`."""
        tracks: list[SpotifyTrack] = []
        offset = 0
        while len(tracks) < max_items:
            limit = min(PAGE_LIMIT_MAX, max_items - len(tracks))
            page = _parse(
                SavedTrackPage, self._get("/me/tracks", {"limit": limit, "offset": offset})
            )
            tracks.extend(item.track for item in page.items if item.track is not None)
            offset += len(page.items)
            if not page.items or page.next is None:
                break
        return tracks[:max_items]

    def top_tracks(
        self, time_range: TimeRange, *, limit: int = PAGE_LIMIT_MAX
    ) -> list[SpotifyTrack]:
        params = {"time_range": time_range, "limit": max(1, min(limit, PAGE_LIMIT_MAX))}
        return _parse(TrackPage, self._get("/me/top/tracks", params)).items

    def recently_played(self, *, limit: int = PAGE_LIMIT_MAX) -> list[SpotifyTrack]:
        params = {"limit": max(1, min(limit, PAGE_LIMIT_MAX))}
        page = _parse(RecentlyPlayedResponse, self._get("/me/player/recently-played", params))
        return [item.track for item in page.items if item.track is not None]

    def playlists(self, *, offset: int = 0) -> PlaylistPage:
        return _parse(PlaylistPage, self._get("/me/playlists", {"limit": 50, "offset": offset}))

    def create_playlist(self, name: str, *, public: bool) -> SpotifyPlaylist:
        return _parse(
            SpotifyPlaylist,
            self._request(
                "/me/playlists", None, method="POST", body={"name": name, "public": public}
            ),
        )

    def add_playlist_tracks(self, playlist_id: str, track_ids: list[str]) -> None:
        for offset in range(0, len(track_ids), 100):
            uris = [f"spotify:track:{track_id}" for track_id in track_ids[offset : offset + 100]]
            self._request(
                f"/playlists/{playlist_id}/items", None, method="POST", body={"uris": uris}
            )

    # Transport ------------------------------------------------------------

    def _get(
        self,
        path: str,
        params: Mapping[str, str | int] | None = None,
        *,
        cache_ttl: timedelta | None = None,
    ) -> dict[str, Any]:
        key = None
        if cache_ttl is not None and self._cache is not None:
            key = f"GET {path}?{urlencode(sorted((params or {}).items()))}"
            cached = self._cache.get(key)
            if cached is not None:
                return cached
        data = self._request(path, params)
        if key is not None and self._cache is not None and cache_ttl is not None:
            self._cache.put(key, data, cache_ttl)
        return data

    def _request(
        self,
        path: str,
        params: Mapping[str, str | int] | None,
        *,
        method: str = "GET",
        body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        refreshed = retried = False
        while True:
            token = self._auth.access_token()
            try:
                response = self._http.request(
                    method,
                    API_BASE + path,
                    params=dict(params or {}),
                    headers={"Authorization": f"Bearer {token}"},
                    json=body,
                )
            except httpx.TransportError:
                if method == "GET" and not retried:
                    retried = True
                    self._sleep(RETRY_DELAY_SECONDS)
                    continue
                raise SpotifyUnavailableError(
                    "Spotify に接続できませんでした（タイムアウトまたは通信エラー）。"
                ) from None

            status = response.status_code
            if status == 401:
                if refreshed:
                    raise SpotifyAuthError(
                        "Spotify の認証が通りませんでした。もう一度ログインしてください。"
                    )
                refreshed = True
                self._auth.refresh()
                continue
            if status == 429:
                raise rate_limit_error(response)
            if status >= 500:
                if method == "GET" and not retried:
                    retried = True
                    self._sleep(RETRY_DELAY_SECONDS)
                    continue
                raise SpotifyUnavailableError(f"Spotify が一時的に利用できません（{status}）。")
            if status >= 400:
                raise SpotifyRequestError(status, _api_error_message(response))
            try:
                parsed: Any = response.json()
            except ValueError:
                raise SpotifyResponseError() from None
            if not isinstance(parsed, dict):
                raise SpotifyResponseError()
            return parsed


def _parse[M: BaseModel](model: type[M], data: dict[str, Any]) -> M:
    try:
        return model.model_validate(data)
    except ValidationError:
        raise SpotifyResponseError() from None


def _api_error_message(response: httpx.Response) -> str:
    """`error.message` from a Web API error body, truncated; falls back to the reason phrase."""
    try:
        body: Any = response.json()
    except ValueError:
        body = None
    error = body.get("error") if isinstance(body, dict) else None
    message = error.get("message") if isinstance(error, dict) else None
    if isinstance(message, str) and message:
        return message[:200]
    return response.reason_phrase or "不明なエラー"
