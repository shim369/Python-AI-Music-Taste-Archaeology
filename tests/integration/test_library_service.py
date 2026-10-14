from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from music_taste.database.models import Album, Artist, RatingEvent, Tag, TrackOriginKind, Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.library import (
    DuplicateTrackError,
    LibraryService,
    NotFoundError,
    TagConflictError,
    TrackFilter,
)


@pytest.fixture
def library(session: Session) -> LibraryService:
    return LibraryService(session)


def add(library: LibraryService, title: str, *artists: str, album: str | None = None) -> int:
    data = ManualTrackInput(title=title, artists=list(artists or ("Artist",)), album=album)
    return library.add_manual_track(data).track.id


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


# --- Input validation -------------------------------------------------------


@pytest.mark.parametrize(
    "kwargs",
    [
        {"title": "   ", "artists": ["A"]},
        {"title": "Song", "artists": []},
        {"title": "Song", "artists": ["  "]},
    ],
)
def test_manual_input_requires_title_and_artist(kwargs: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ManualTrackInput.model_validate(kwargs)


@pytest.mark.parametrize("score", [0, 6])
def test_rating_input_rejects_out_of_range_score(score: int) -> None:
    with pytest.raises(ValidationError):
        RatingInput(verdict=Verdict.LIKE, score=score)


def test_blank_optional_fields_become_none() -> None:
    assert ManualTrackInput(title="S", artists=["A"], album="  ").album is None
    assert RatingInput(verdict=Verdict.LIKE, comment="  ").comment is None


# --- Tracks ---------------------------------------------------------------


def test_add_manual_track(library: LibraryService) -> None:
    result = library.add_manual_track(
        ManualTrackInput(title=" Song ", artists=["Main", "Guest"], album="LP")
    )

    track = result.track
    assert track.title == "Song"
    assert track.artists == ("Main", "Guest")
    assert track.album == "LP"
    assert track.verdict is Verdict.UNRATED
    assert track.origins == (TrackOriginKind.MANUAL,)
    assert track.pseudonym == f"T{track.id:04d}"
    assert result.possible_duplicates == ()


def test_exact_duplicate_is_rejected_ignoring_case_and_width(library: LibraryService) -> None:
    first = add(library, "Song", "Artist")

    with pytest.raises(DuplicateTrackError) as exc:
        add(library, "ＳＯＮＧ", "artist")  # noqa: RUF001

    assert exc.value.existing_track_id == first


def test_same_title_by_different_artist_is_allowed(library: LibraryService) -> None:
    add(library, "Song", "A")
    add(library, "Song", "B")

    assert len(library.list_tracks()) == 2


def test_other_versions_are_added_but_reported_as_possible_duplicates(
    library: LibraryService,
) -> None:
    original = add(library, "Song", "A")

    result = library.add_manual_track(ManualTrackInput(title="Song (Live)", artists=["A"]))

    assert [t.id for t in result.possible_duplicates] == [original]
    assert len(library.list_tracks()) == 2


def test_artists_are_reused_by_normalized_name(library: LibraryService, session: Session) -> None:
    add(library, "One", "The Band")
    add(library, "Two", "the band")

    assert count(session, Artist) == 1


def test_duplicate_artist_names_in_one_input_are_collapsed(library: LibraryService) -> None:
    track_id = add(library, "Song", "A", "A")

    assert library.get_track(track_id).artists == ("A",)


def test_album_reused_only_for_same_primary_artist(
    library: LibraryService, session: Session
) -> None:
    add(library, "One", "A", album="Greatest Hits")
    add(library, "Two", "A", album="Greatest Hits")
    add(library, "Three", "B", album="Greatest Hits")

    assert count(session, Album) == 2


def test_delete_track_keeps_tags_and_artists(library: LibraryService, session: Session) -> None:
    track_id = add(library, "Song", "A")
    tag = library.create_tag(TagInput(name="哀愁"))
    library.set_track_tags(track_id, [tag.id])
    library.rate_track(track_id, RatingInput(verdict=Verdict.LIKE))

    library.delete_track(track_id)

    assert library.list_tracks() == []
    assert count(session, Tag) == 1
    assert count(session, Artist) == 1
    assert count(session, RatingEvent) == 0


def test_missing_track_raises_not_found(library: LibraryService) -> None:
    with pytest.raises(NotFoundError):
        library.get_track(999)
    with pytest.raises(NotFoundError):
        library.rate_track(999, RatingInput(verdict=Verdict.LIKE))


# --- Ratings --------------------------------------------------------------


def test_rate_and_update_rating_records_history(library: LibraryService, session: Session) -> None:
    track_id = add(library, "Song")

    first = library.rate_track(track_id, RatingInput(verdict=Verdict.LIKE, score=4, comment="good"))
    second = library.rate_track(track_id, RatingInput(verdict=Verdict.DISLIKE, score=2))

    assert first.verdict is Verdict.LIKE and first.score == 4 and first.comment == "good"
    assert second.verdict is Verdict.DISLIKE and second.comment is None
    assert second.rated_at is not None and first.rated_at is not None
    assert second.rated_at >= first.rated_at
    events = session.scalars(select(RatingEvent).order_by(RatingEvent.id)).all()
    assert [(e.verdict, e.score) for e in events] == [(Verdict.LIKE, 4), (Verdict.DISLIKE, 2)]


def test_comment_only_change_does_not_add_history(
    library: LibraryService, session: Session
) -> None:
    track_id = add(library, "Song")
    library.rate_track(track_id, RatingInput(verdict=Verdict.LIKE))

    library.rate_track(track_id, RatingInput(verdict=Verdict.LIKE, comment="still good"))

    assert count(session, RatingEvent) == 1
    assert library.get_track(track_id).comment == "still good"


def test_clear_rating(library: LibraryService, session: Session) -> None:
    track_id = add(library, "Song")
    library.rate_track(track_id, RatingInput(verdict=Verdict.LIKE))

    cleared = library.clear_rating(track_id)
    library.clear_rating(track_id)  # idempotent

    assert cleared.verdict is Verdict.UNRATED
    assert cleared.rated_at is None
    events = session.scalars(select(RatingEvent).order_by(RatingEvent.id)).all()
    assert [e.verdict for e in events] == [Verdict.LIKE, Verdict.UNRATED]


# --- Tags -----------------------------------------------------------------


def test_tag_names_conflict_ignoring_case_and_width(library: LibraryService) -> None:
    library.create_tag(TagInput(name="Guitar"))

    with pytest.raises(TagConflictError):
        library.create_tag(TagInput(name="ｇｕｉｔａｒ"))  # noqa: RUF001


def test_rename_tag(library: LibraryService) -> None:
    tag = library.create_tag(TagInput(name="浮遊感"))
    other = library.create_tag(TagInput(name="緊張感"))

    renamed = library.update_tag(tag.id, TagInput(name="浮遊感 ", description="空間系"))
    assert renamed.description == "空間系"
    with pytest.raises(TagConflictError):
        library.update_tag(tag.id, TagInput(name=other.name))


def test_set_track_tags_replaces_and_marks_reviewed(library: LibraryService) -> None:
    track_id = add(library, "Song")
    a = library.create_tag(TagInput(name="A"))
    b = library.create_tag(TagInput(name="B"))
    c = library.create_tag(TagInput(name="C"))

    library.set_track_tags(track_id, [a.id, b.id])
    track = library.set_track_tags(track_id, [b.id, c.id], reviewed=True)

    assert track.tags == ("B", "C")
    assert track.tags_reviewed is True
    assert library.set_track_tags(track_id, [b.id]).tags_reviewed is True  # None keeps flag
    assert library.set_track_tags(track_id, [], reviewed=False).tags_reviewed is False


def test_set_track_tags_rejects_unknown_tag(library: LibraryService) -> None:
    track_id = add(library, "Song")

    with pytest.raises(NotFoundError):
        library.set_track_tags(track_id, [999])


def test_merge_tags(library: LibraryService) -> None:
    t1, t2, t3 = add(library, "1"), add(library, "2"), add(library, "3")
    src = library.create_tag(TagInput(name="ギター"))
    dst = library.create_tag(TagInput(name="ギターの質感"))
    library.set_track_tags(t1, [src.id])
    library.set_track_tags(t2, [src.id, dst.id])
    library.set_track_tags(t3, [dst.id])

    merged = library.merge_tags(src.id, dst.id)

    assert merged.track_count == 3
    assert [t.name for t in library.list_tags()] == ["ギターの質感"]
    assert library.get_track(t2).tags == ("ギターの質感",)
    with pytest.raises(TagConflictError):
        library.merge_tags(dst.id, dst.id)


def test_delete_tag_removes_links_only(library: LibraryService) -> None:
    track_id = add(library, "Song")
    tag = library.create_tag(TagInput(name="A"))
    library.set_track_tags(track_id, [tag.id])

    library.delete_tag(tag.id)

    assert library.get_track(track_id).tags == ()
    assert library.list_tags() == []


# --- Filtering and queue ---------------------------------------------------


def test_filters(library: LibraryService) -> None:
    liked = add(library, "Blue Song", "A", album="Sky")
    disliked = add(library, "Red Song", "B")
    unrated = add(library, "Green", "C")
    tag = library.create_tag(TagInput(name="哀愁"))
    library.rate_track(liked, RatingInput(verdict=Verdict.LIKE))
    library.rate_track(disliked, RatingInput(verdict=Verdict.DISLIKE))
    library.set_track_tags(liked, [tag.id], reviewed=True)

    def ids(f: TrackFilter) -> list[int]:
        return [t.id for t in library.list_tracks(f)]

    assert ids(TrackFilter(text="song")) == [liked, disliked]
    assert ids(TrackFilter(text="sky")) == [liked]  # album is searchable
    assert ids(TrackFilter(verdicts=frozenset({Verdict.UNRATED}))) == [unrated]
    assert ids(TrackFilter(tag_ids=frozenset({tag.id}))) == [liked]
    assert ids(TrackFilter(origin=TrackOriginKind.SAVED)) == []
    assert ids(TrackFilter(tags_unreviewed_only=True)) == [disliked, unrated]


def test_queue_returns_unrated_tracks_in_insertion_order(library: LibraryService) -> None:
    first, second, third = add(library, "1"), add(library, "2"), add(library, "3")
    library.rate_track(first, RatingInput(verdict=Verdict.LIKE))

    next_track = library.next_in_queue()
    assert library.queue_size() == 2
    assert next_track is not None and next_track.id == second
    skipped = library.next_in_queue(skip_ids=[second])
    assert skipped is not None and skipped.id == third
    assert library.next_in_queue(skip_ids=[second, third]) is None


def test_explicit_unrated_verdict_stays_in_queue(library: LibraryService) -> None:
    track_id = add(library, "Song")

    library.rate_track(track_id, RatingInput(verdict=Verdict.UNRATED, comment="later"))

    assert library.queue_size() == 1


def test_submit_queue_item_rates_tags_and_marks_reviewed(library: LibraryService) -> None:
    track_id = add(library, "Song")
    tag = library.create_tag(TagInput(name="リズム"))

    track = library.submit_queue_item(
        track_id, RatingInput(verdict=Verdict.LIKE, score=5), [tag.id]
    )

    assert track.verdict is Verdict.LIKE
    assert track.tags == ("リズム",)
    assert track.tags_reviewed is True
    assert library.queue_size() == 0
