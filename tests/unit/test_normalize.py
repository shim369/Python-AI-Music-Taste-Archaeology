from __future__ import annotations

import pytest

from music_taste.utils.normalize import loose_title, loose_track_key, normalize_text, track_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Hello   World ", "hello world"),
        ("ＡＢＣ　ｄｅｆ", "abc def"),  # full-width letters and space  # noqa: RUF001
        ("ｶﾀｶﾅ", "カタカナ"),  # half-width katakana
        ("Straße", "strasse"),
    ],
)
def test_normalize_text(raw: str, expected: str) -> None:
    assert normalize_text(raw) == expected


def test_track_key_ignores_case_and_width() -> None:
    assert track_key("Song", "Artist") == track_key("ＳＯＮＧ", " artist ")  # noqa: RUF001


def test_track_key_keeps_versions_distinct() -> None:
    assert track_key("Song", "A") != track_key("Song - Remastered 2011", "A")


@pytest.mark.parametrize(
    "title",
    [
        "Song (Remastered 2011)",
        "Song - Remastered 2011",
        "Song \u2013 Live",
        "Song [Bonus Track]",
        "Song feat. Someone",
        "Song（Live）",  # full-width brackets are normalized by NFKC
    ],
)
def test_loose_title_strips_version_markers(title: str) -> None:
    assert loose_title(title) == "song"


def test_loose_key_includes_artist() -> None:
    assert loose_track_key("Song (Live)", "A") != loose_track_key("Song", "B")
