"""Tracks, ratings, tags and the rating queue."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from music_taste.api.deps import SessionDep, require_login, song_names
from music_taste.database.models import TrackOriginKind, Verdict
from music_taste.schemas.library import ManualTrackInput, RatingInput, TagInput
from music_taste.services.data_admin.export import tracks_to_csv
from music_taste.services.library import (
    AddTrackResult,
    LibraryService,
    TagSummary,
    TrackFilter,
    TrackSummary,
)

router = APIRouter(
    prefix="/api", tags=["library"], dependencies=[Depends(require_login), Depends(song_names)]
)


class TrackTagsInput(BaseModel):
    tag_ids: list[int] = Field(default_factory=list, max_length=200)
    # True: every tag was considered, so a missing tag means "does not apply".
    reviewed: bool | None = None


class QueueState(BaseModel):
    size: int
    next: TrackSummary | None


class QueueSubmission(BaseModel):
    rating: RatingInput
    tag_ids: list[int] = Field(default_factory=list, max_length=200)


class TagMergeInput(BaseModel):
    target_id: int


# Tracks -------------------------------------------------------------------


@router.get("/tracks")
def list_tracks(
    session: SessionDep,
    q: str = "",
    verdict: Annotated[list[Verdict] | None, Query()] = None,
    tag_id: Annotated[list[int] | None, Query()] = None,
    origin: TrackOriginKind | None = None,
    tags_unreviewed: bool = False,
) -> list[TrackSummary]:
    track_filter = TrackFilter(
        text=q.strip(),
        verdicts=frozenset(verdict or ()),
        tag_ids=frozenset(tag_id or ()),
        origin=origin,
        tags_unreviewed_only=tags_unreviewed,
    )
    return LibraryService(session).list_tracks(track_filter)


@router.post("/tracks", status_code=status.HTTP_201_CREATED)
def add_track(data: ManualTrackInput, session: SessionDep) -> AddTrackResult:
    return LibraryService(session).add_manual_track(data)


@router.get("/tracks/{track_id}")
def get_track(track_id: int, session: SessionDep) -> TrackSummary:
    return LibraryService(session).get_track(track_id)


@router.delete("/tracks/{track_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_track(track_id: int, session: SessionDep) -> None:
    LibraryService(session).delete_track(track_id)


@router.put("/tracks/{track_id}/rating")
def rate_track(track_id: int, data: RatingInput, session: SessionDep) -> TrackSummary:
    return LibraryService(session).rate_track(track_id, data)


@router.delete("/tracks/{track_id}/rating")
def clear_rating(track_id: int, session: SessionDep) -> TrackSummary:
    return LibraryService(session).clear_rating(track_id)


@router.put("/tracks/{track_id}/tags")
def set_track_tags(track_id: int, data: TrackTagsInput, session: SessionDep) -> TrackSummary:
    return LibraryService(session).set_track_tags(track_id, data.tag_ids, reviewed=data.reviewed)


@router.get("/export/tracks.csv")
def export_tracks(session: SessionDep) -> Response:
    return Response(
        tracks_to_csv(LibraryService(session).list_tracks()),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="music_taste_library.csv"'},
    )


# Rating queue -------------------------------------------------------------


@router.get("/queue")
def queue(session: SessionDep, skip: Annotated[list[int] | None, Query()] = None) -> QueueState:
    library = LibraryService(session)
    return QueueState(size=library.queue_size(), next=library.next_in_queue(skip or ()))


@router.post("/queue/{track_id}")
def submit_queue_item(track_id: int, data: QueueSubmission, session: SessionDep) -> TrackSummary:
    return LibraryService(session).submit_queue_item(track_id, data.rating, data.tag_ids)


# Tags ---------------------------------------------------------------------


@router.get("/tags")
def list_tags(session: SessionDep) -> list[TagSummary]:
    return LibraryService(session).list_tags()


@router.post("/tags", status_code=status.HTTP_201_CREATED)
def create_tag(data: TagInput, session: SessionDep) -> TagSummary:
    return LibraryService(session).create_tag(data)


@router.put("/tags/{tag_id}")
def update_tag(tag_id: int, data: TagInput, session: SessionDep) -> TagSummary:
    return LibraryService(session).update_tag(tag_id, data)


@router.post("/tags/{tag_id}/merge")
def merge_tag(tag_id: int, data: TagMergeInput, session: SessionDep) -> TagSummary:
    """Moves every track from this tag to `target_id`, then deletes this tag."""
    return LibraryService(session).merge_tags(tag_id, data.target_id)


@router.delete("/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tag(tag_id: int, session: SessionDep) -> None:
    LibraryService(session).delete_tag(tag_id)
