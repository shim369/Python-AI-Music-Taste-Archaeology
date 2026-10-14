"""Text normalization used for duplicate detection.

`track_key` is strict and backs a unique constraint. `loose_track_key` strips
version markers ("feat.", "Remastered", bracketed notes) and is only used to
*suggest* possible duplicates, never to merge automatically: different
versions of a song are legitimately different tracks.
"""

from __future__ import annotations

import re
import unicodedata

_WHITESPACE = re.compile(r"\s+")
_BRACKETED = re.compile(r"\s*[\(\[\{].*?[\)\]\}]")
_DASH_SUFFIX = re.compile(r"\s+[-\u2013\u2014]\s+.*$")
_FEATURING = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+.*$")


def normalize_text(value: str) -> str:
    """NFKC + casefold + collapsed whitespace. Full-width and half-width forms compare equal."""
    text = unicodedata.normalize("NFKC", value).casefold()
    return _WHITESPACE.sub(" ", text).strip()


def track_key(title: str, primary_artist: str) -> str:
    return f"{normalize_text(title)}|{normalize_text(primary_artist)}"


def loose_title(title: str) -> str:
    text = normalize_text(title)
    text = _BRACKETED.sub("", text)
    text = _DASH_SUFFIX.sub("", text)
    text = _FEATURING.sub("", text)
    return text.strip()


def loose_track_key(title: str, primary_artist: str) -> str:
    return f"{loose_title(title)}|{normalize_text(primary_artist)}"
