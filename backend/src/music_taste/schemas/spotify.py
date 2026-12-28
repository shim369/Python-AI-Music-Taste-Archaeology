"""Lenient models for the Spotify Web API responses this app uses.

Only the fields needed to identify, display and link a track are kept (Policy I.1.1).
Everything else is ignored, and optional fields default to None so that further
removals by Spotify (as in February 2026) degrade gracefully instead of failing.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class SpotifyImage(_Lenient):
    url: str
    width: int | None = None
    height: int | None = None


class SpotifyArtistRef(_Lenient):
    id: str | None = None
    name: str


class SpotifyAlbumRef(_Lenient):
    id: str | None = None
    name: str
    images: list[SpotifyImage] = Field(default_factory=list)
    release_date: str | None = None

    def best_image_url(self, target_width: int = 300) -> str | None:
        """The smallest image at least `target_width` wide, else the largest available."""
        if not self.images:
            return None
        sized = [i for i in self.images if i.width is not None]
        if not sized:
            return self.images[0].url
        wide_enough = [i for i in sized if (i.width or 0) >= target_width]
        pick = (
            min(wide_enough, key=lambda i: i.width or 0)
            if wide_enough
            else max(sized, key=lambda i: i.width or 0)
        )
        return pick.url


class SpotifyTrack(_Lenient):
    id: str | None = None  # None for local files in a user's library
    name: str
    artists: list[SpotifyArtistRef] = Field(default_factory=list)
    album: SpotifyAlbumRef | None = None
    duration_ms: int | None = None
    external_ids: dict[str, str] = Field(default_factory=dict)
    external_urls: dict[str, str] = Field(default_factory=dict)
    is_local: bool = False

    @property
    def spotify_url(self) -> str | None:
        return self.external_urls.get("spotify")

    @property
    def isrc(self) -> str | None:
        return self.external_ids.get("isrc")


class TrackPage(_Lenient):
    items: list[SpotifyTrack] = Field(default_factory=list)
    total: int = 0
    offset: int = 0
    limit: int = 0
    next: str | None = None


class SearchResponse(_Lenient):
    tracks: TrackPage = Field(default_factory=TrackPage)


class SavedTrackItem(_Lenient):
    track: SpotifyTrack | None = None


class SavedTrackPage(_Lenient):
    items: list[SavedTrackItem] = Field(default_factory=list)
    total: int = 0
    offset: int = 0
    next: str | None = None


class PlayHistoryItem(_Lenient):
    track: SpotifyTrack | None = None


class RecentlyPlayedResponse(_Lenient):
    items: list[PlayHistoryItem] = Field(default_factory=list)


class SpotifyUser(_Lenient):
    id: str
    account_id: str | None = None
    display_name: str | None = None


class SpotifyPlaylist(_Lenient):
    id: str = Field(pattern=r"^[A-Za-z0-9]+$")
    name: str
    images: list[SpotifyImage] = Field(default_factory=list)
    external_urls: dict[str, str] = Field(default_factory=dict)
    public: bool | None = None


class PlaylistPage(_Lenient):
    items: list[SpotifyPlaylist | None] = Field(default_factory=list)
    total: int = 0
    offset: int = 0
    next: str | None = None


class TokenResponse(_Lenient):
    access_token: str
    token_type: str = "Bearer"  # noqa: S105 (a scheme name, not a secret)
    expires_in: int
    scope: str = ""
    refresh_token: str | None = None


class StoredToken(_Lenient):
    """What the app persists between runs. Never logged; see services/spotify/tokens.py."""

    access_token: str = Field(repr=False)
    refresh_token: str = Field(repr=False)
    expires_at: datetime
    scope: str = ""
    # From GET /me, so the UI can show which account is connected without another request.
    display_name: str | None = None
