from __future__ import annotations

import csv
import io

from music_taste.database.models import Verdict
from music_taste.services.data_admin.export import COLUMNS, tracks_to_csv
from tests.factories import GUITAR, MELANCHOLY, track


def read(data: bytes) -> list[dict[str, str]]:
    assert data.startswith("﻿".encode())
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def test_header_only_for_empty_library() -> None:
    data = tracks_to_csv([])

    assert data.decode("utf-8-sig").strip() == ",".join(COLUMNS)


def test_rows_round_trip() -> None:
    rows = read(
        tracks_to_csv(
            [
                track(
                    1,
                    Verdict.LIKE,
                    score=4,
                    artists=((1, "Main"), (2, "Guest")),
                    album=(1, "LP, Deluxe"),
                    tags=(GUITAR, MELANCHOLY),
                    comment='line "quoted"\nsecond line',
                ),
                track(2),
            ]
        )
    )

    first, second = rows
    assert first["title"] == "Song 1"
    assert first["artists"] == "Main; Guest"
    assert first["album"] == "LP, Deluxe"
    assert first["verdict"] == "like" and first["score"] == "4"
    assert first["comment"] == 'line "quoted"\nsecond line'
    assert first["tags"] == "ギターの質感; 哀愁"
    assert first["tags_reviewed"] == "true"
    assert first["rated_at"].startswith("2026-01-01T00:00:00")
    assert second["verdict"] == "unrated" and second["score"] == "" and second["rated_at"] == ""


def test_formula_like_cells_are_neutralized() -> None:
    rows = read(tracks_to_csv([track(1, Verdict.LIKE, comment='=HYPERLINK("x")')]))

    assert rows[0]["comment"] == '\'=HYPERLINK("x")'
