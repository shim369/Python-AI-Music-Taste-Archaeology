"""Keeps names of music out of free text that goes to Gemini (design §2.4).

Titles, artists and albums may come from Spotify, and Spotify's Developer Policy (III.14)
forbids ingesting Spotify Content into an AI model.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from music_taste.services.gemini.errors import NamesUnreadError
from music_taste.services.library import TrackSummary
from music_taste.utils.normalize import loose_title, normalize_text

# Titles of *other* songs that are shorter than this are mostly everyday words ("夜", "雨").
MIN_OTHER_TITLE = 3
_LINK = re.compile(r"://|spotify[:.]|www\.")


def require_names(tracks: Iterable[TrackSummary]) -> None:
    """Call it before anything is sent: a name that was not read cannot be kept out."""
    if not all(t.named for t in tracks):
        raise NamesUnreadError


def has_link(text: str) -> bool:
    """A link can carry a Spotify ID."""
    return _LINK.search(normalize_text(text)) is not None


def find_name(text: str, track: TrackSummary, tracks: Sequence[TrackSummary]) -> str | None:
    """The first name of music in the library that the text contains.

    Every artist counts, and everything about the song itself. Of the other songs only
    titles that are long enough count.
    """
    others = (t.title for t in tracks if len(loose_title(t.title)) >= MIN_OTHER_TITLE)
    names = [track.title, track.album or "", *track.artists, *artist_names(tracks), *others]
    haystack = normalize_text(text)
    return next((name for name in names if _contains(haystack, name)), None)


def artist_names(tracks: Iterable[TrackSummary]) -> list[str]:
    return list(dict.fromkeys(name for t in tracks for name in t.artists))


def _contains(haystack: str, name: str) -> bool:
    # Without "(feat. ...)" and "- Remastered", which nobody writes in a comment.
    return any(
        re.search(_pattern(needle), haystack) is not None
        for needle in {normalize_text(name), loose_title(name)}
        if needle
    )


def _pattern(needle: str) -> str:
    """Latin names match whole words only: "Air" is not in "fair". Japanese has no spaces."""
    before = r"(?<![a-z0-9])" if re.match(r"[a-z0-9]", needle) else ""
    after = r"(?![a-z0-9])" if re.search(r"[a-z0-9]$", needle) else ""
    return before + re.escape(needle) + after
