"""Tag suggestions worded by Gemini from the user's own comment."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.api.errors import error_response
from music_taste.services.gemini.client import TIMEOUT, open_gemini
from music_taste.services.gemini.errors import GeminiError
from music_taste.services.tagging.service import TagSuggestions, TagSuggestionService

router = APIRouter(
    prefix="/api", tags=["tagging"], dependencies=[Depends(require_login), Depends(song_names)]
)


class SuggestionState(BaseModel):
    gemini_enabled: bool


class CommentInput(BaseModel):
    track_id: int
    comment: str = Field(pattern=r"\S", max_length=5000)


@router.get("/tag-suggestions")
def suggestion_state(settings: SettingsDep) -> SuggestionState:
    return SuggestionState(gemini_enabled=settings.gemini_enabled)


@router.post("/tag-suggestions", response_model=None)
def suggest_tags(
    data: CommentInput, session: SessionDep, settings: SettingsDep
) -> TagSuggestions | JSONResponse:
    try:
        with httpx.Client(timeout=TIMEOUT) as http:
            return TagSuggestionService(session).suggest(
                data.track_id, data.comment, open_gemini(settings, http)
            )
    except GeminiError as exc:
        # Returned, not raised: the session then commits the record of the failed run.
        return error_response(exc.http_status, exc.code, str(exc))
