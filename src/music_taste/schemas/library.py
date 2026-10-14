"""Validated user input for the library."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from music_taste.database.models import Verdict

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)


class ManualTrackInput(_Input):
    title: NonEmptyStr = Field(max_length=500)
    artists: list[NonEmptyStr] = Field(min_length=1, max_length=20)
    album: str | None = Field(default=None, max_length=500)

    @field_validator("album")
    @classmethod
    def _blank_album_is_none(cls, value: str | None) -> str | None:
        return value or None

    @property
    def primary_artist(self) -> str:
        return self.artists[0]


class RatingInput(_Input):
    verdict: Verdict
    score: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=5000)

    @field_validator("comment")
    @classmethod
    def _blank_comment_is_none(cls, value: str | None) -> str | None:
        return value or None


class TagInput(_Input):
    name: NonEmptyStr = Field(max_length=100)
    description: str | None = Field(default=None, max_length=1000)

    @field_validator("description")
    @classmethod
    def _blank_description_is_none(cls, value: str | None) -> str | None:
        return value or None
