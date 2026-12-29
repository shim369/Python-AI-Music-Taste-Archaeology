from __future__ import annotations

from music_taste.database.models import Verdict
from music_taste.services.hypothesis.picks import Basis, JudgedRule, Match, pick_tracks
from music_taste.services.hypothesis.rules import Direction, Metric, Rule, judge
from music_taste.services.library import TagSummary, TrackSummary
from tests.factories import GUITAR, MELANCHOLY, T, track


def judged(tag: TagSummary, tracks: list[TrackSummary]) -> JudgedRule:
    rule = Rule(tag_ids=(tag.id,), metric=Metric.LIKE_RATE, direction=Direction.HIGHER)
    judgement = judge(rule, tracks, {GUITAR.id, MELANCHOLY.id}, T)
    return JudgedRule(title=tag.name, rule=rule, tag_names=(tag.name,), judgement=judgement)


def rated(tag: TagSummary, verdict: Verdict, n: int, start: int, artist: int) -> list[TrackSummary]:
    return [
        track(start + i, verdict, tags=(tag,), artists=((artist, f"Artist {artist}"),))
        for i in range(n)
    ]


# Guitar tracks are liked (artist 1), melancholy tracks are not (artist 2).
RATED = rated(GUITAR, Verdict.LIKE, 6, 100, 1) + rated(MELANCHOLY, Verdict.DISLIKE, 6, 200, 2)


def test_picks_by_tag_then_by_artist_and_says_why() -> None:
    tracks = [
        *RATED,
        track(1, reviewed=False, artists=((1, "Artist 1"),)),
        track(2, tags=(GUITAR,), artists=((3, "Artist 3"),)),
        track(3, reviewed=False, artists=((9, "知らない人"),)),
    ]

    picks = pick_tracks(tracks, [judged(GUITAR, tracks)])

    assert [(p.track.id, p.match, p.basis) for p in picks] == [
        (2, Match.TAG, Basis.SUPPORTED),
        (1, Match.ARTIST, Basis.SUPPORTED),
    ]
    assert picks[1].reason == ("Artist 1 のタグ付け済み6曲のうち6曲に #ギターの質感 が付いています")


def test_a_disliked_combination_is_left_out() -> None:
    both = track(1, tags=(GUITAR, MELANCHOLY), artists=((3, "x"),))
    tracks = [*RATED, both]
    assert pick_tracks(tracks, [judged(GUITAR, tracks), judged(MELANCHOLY, tracks)]) == []


def test_a_reviewed_track_without_the_tag_is_not_guessed() -> None:
    tracks = [*RATED, track(1, reviewed=True, artists=((1, "Artist 1"),))]
    assert pick_tracks(tracks, [judged(GUITAR, tracks)]) == []


def test_little_data_gives_tracks_to_test_with() -> None:
    tracks = [
        track(10, Verdict.LIKE, tags=(GUITAR,)),
        track(11, Verdict.DISLIKE),
        track(1, tags=(GUITAR,), artists=((3, "x"),)),
    ]
    [pick] = pick_tracks(tracks, [judged(GUITAR, tracks)])
    assert pick.basis is Basis.TESTING


def test_limits_per_artist_and_in_total() -> None:
    same = [track(i, tags=(GUITAR,), artists=((3, "same"),)) for i in range(1, 6)]
    other = [track(i, tags=(GUITAR,), artists=((i, f"a{i}"),)) for i in range(20, 40)]
    tracks = [*RATED, *same, *other]
    picks = pick_tracks(tracks, [judged(GUITAR, tracks)])
    assert len(picks) == 10
    assert sum(1 for p in picks if p.track.primary_artist == "same") == 2


def test_rated_tracks_are_never_picked() -> None:
    assert pick_tracks(RATED, [judged(GUITAR, RATED)]) == []
