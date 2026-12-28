"""Spotify Web API response bodies for mocked tests (shapes follow the 2026 docs)."""

from __future__ import annotations

from typing import Any


def track_json(
    track_id: str = "trk1",
    name: str = "Song",
    *,
    artists: tuple[tuple[str | None, str], ...] = (("art1", "Artist"),),
    album: tuple[str, str] | None = ("alb1", "Album"),
    is_local: bool = False,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": None if is_local else track_id,
        "name": name,
        "artists": [{"id": aid, "name": aname} for aid, aname in artists],
        "duration_ms": 201000,
        "external_ids": {"isrc": f"ISRC{track_id}"},
        "external_urls": {"spotify": f"https://open.spotify.com/track/{track_id}"},
        "is_local": is_local,
        # Fields the app must ignore.
        "explicit": False,
        "available_markets": ["JP"],
    }
    if album is not None:
        body["album"] = {
            "id": album[0],
            "name": album[1],
            "release_date": "2020-05-01",
            "images": [
                {"url": "https://i.scdn.co/640", "width": 640, "height": 640},
                {"url": "https://i.scdn.co/300", "width": 300, "height": 300},
                {"url": "https://i.scdn.co/64", "width": 64, "height": 64},
            ],
        }
    return body


def search_json(
    tracks: list[dict[str, Any]], *, offset: int = 0, total: int | None = None
) -> dict[str, Any]:
    return {
        "tracks": {
            "items": tracks,
            "offset": offset,
            "limit": 10,
            "total": total if total is not None else len(tracks),
            "next": None,
        }
    }


def token_json(
    access: str = "access-1", refresh: str | None = "refresh-1", expires_in: int = 3600
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": expires_in,
        "scope": "user-library-read user-top-read user-read-recently-played",
    }
    if refresh is not None:
        body["refresh_token"] = refresh
    return body
