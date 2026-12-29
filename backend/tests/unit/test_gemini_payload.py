from __future__ import annotations

from music_taste.database.models import Verdict
from music_taste.services.gemini.payload import build_payload
from music_taste.services.library import TagSummary
from tests.factories import GUITAR, MELANCHOLY, T, track

TAGS = [GUITAR, MELANCHOLY]


def test_counts_only_rated_tracks_with_reviewed_tags() -> None:
    tracks = [
        track(1, Verdict.LIKE, score=5, tags=(GUITAR, MELANCHOLY)),
        track(2, Verdict.DISLIKE, score=2, tags=(GUITAR, MELANCHOLY)),
        track(3, Verdict.LIKE),
        track(4, Verdict.LIKE, tags=(GUITAR,), reviewed=False),
        track(5, tags=(GUITAR,)),
    ]

    payload = build_payload(tracks, TAGS, T).payload

    assert payload.all_tracks.n == 3
    guitar = next(t for t in payload.tags if t.tag == GUITAR.name)
    assert (guitar.with_tag.n, guitar.with_tag.like_rate, guitar.with_tag.mean_score) == (
        2,
        0.5,
        3.5,
    )
    assert (guitar.without_tag.n, guitar.without_tag.like_rate) == (1, 1.0)
    [pair] = payload.tag_pairs
    assert set(pair.tags) == {GUITAR.name, MELANCHOLY.name}
    assert pair.with_both.n == 2


def test_nothing_that_identifies_music_is_sent() -> None:
    """Spotify Developer Policy III.14: no Spotify Content goes into an AI model."""
    secret = TagSummary(id=9, name="secret band", description="メモ", track_count=0)
    tracks = [
        track(
            1234,
            Verdict.LIKE,
            score=5,
            artists=((77, "Secret Band"),),
            album=(88, "Secret Album"),
            tags=(GUITAR, secret),
            comment="秘密のコメント",
        )
    ]

    built = build_payload(tracks, [GUITAR, secret], T)
    sent = built.payload.model_dump_json().lower()

    for private in ("song 1234", "secret", "1234", "77", "88", "コメント", "メモ", "2026"):
        assert private not in sent
    assert built.withheld_tags == ["secret band"]
    # The shape is an allowlist: adding a field has to be a deliberate change here too.
    assert set(built.payload.model_dump()) == {"min_group_size", "all_tracks", "tags", "tag_pairs"}
    assert set(built.payload.tags[0].model_dump()) == {"tag", "with_tag", "without_tag"}
    assert set(built.payload.all_tracks.model_dump()) == {"n", "like_rate", "mean_score"}


def test_empty_library() -> None:
    payload = build_payload([], [], T).payload
    assert payload.all_tracks.n == 0
    assert payload.tags == []
