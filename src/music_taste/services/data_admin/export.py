"""CSV export of the library (for backup and portability, not for re-import)."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence

from music_taste.services.library import TrackSummary

COLUMNS = [
    "track_id",
    "title",
    "artists",
    "album",
    "verdict",
    "score",
    "comment",
    "rated_at",
    "tags",
    "tags_reviewed",
    "metadata_source",
    "origins",
    "spotify_url",
    "created_at",
]

_LIST_SEPARATOR = "; "
# Leading characters that make spreadsheet apps evaluate a cell as a formula.
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def tracks_to_csv(tracks: Sequence[TrackSummary]) -> bytes:
    """UTF-8 with BOM so spreadsheet apps detect the encoding of Japanese text."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for t in tracks:
        writer.writerow(
            _cell(v)
            for v in (
                t.id,
                t.title,
                _LIST_SEPARATOR.join(t.artists),
                t.album,
                t.verdict.value,
                t.score,
                t.comment,
                t.rated_at.isoformat() if t.rated_at else None,
                _LIST_SEPARATOR.join(t.tags),
                str(t.tags_reviewed).lower(),
                t.metadata_source.value,
                _LIST_SEPARATOR.join(o.value for o in t.origins),
                t.spotify_url,
                t.created_at.isoformat(),
            )
        )
    return ("﻿" + buffer.getvalue()).encode("utf-8")
