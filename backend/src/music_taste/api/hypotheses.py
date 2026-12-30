"""Hypotheses worded by Gemini and checked by the app. They are stations in `/api/next`."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.api.errors import error_response
from music_taste.services.gemini.client import TIMEOUT, open_gemini
from music_taste.services.gemini.errors import GeminiError
from music_taste.services.hypothesis.service import (
    GenerateResult,
    HypothesisService,
    HypothesisView,
    Preview,
    ReviseResult,
)

router = APIRouter(
    prefix="/api", tags=["hypotheses"], dependencies=[Depends(require_login), Depends(song_names)]
)


class HypothesesState(BaseModel):
    gemini_enabled: bool
    preview: Preview
    hypotheses: list[HypothesisView]


@router.get("/hypotheses")
def list_hypotheses(session: SessionDep, settings: SettingsDep) -> HypothesesState:
    service = HypothesisService(session, settings.thresholds)
    return HypothesesState(
        gemini_enabled=settings.gemini_enabled,
        preview=service.preview(),
        hypotheses=service.list_active(),
    )


@router.post("/hypotheses/generate", response_model=None)
def generate(session: SessionDep, settings: SettingsDep) -> GenerateResult | JSONResponse:
    try:
        with httpx.Client(timeout=TIMEOUT) as http:
            return HypothesisService(session, settings.thresholds).generate(
                open_gemini(settings, http)
            )
    except GeminiError as exc:
        # Returned, not raised: the session then commits the record of the failed run.
        return error_response(exc.http_status, exc.code, str(exc))


@router.post("/hypotheses/{hypothesis_id}/revise", response_model=None)
def revise(
    hypothesis_id: int, session: SessionDep, settings: SettingsDep
) -> ReviseResult | JSONResponse:
    try:
        with httpx.Client(timeout=TIMEOUT) as http:
            return HypothesisService(session, settings.thresholds).revise(
                hypothesis_id, open_gemini(settings, http)
            )
    except GeminiError as exc:
        return error_response(exc.http_status, exc.code, str(exc))


@router.delete("/hypotheses/{hypothesis_id}", status_code=status.HTTP_204_NO_CONTENT)
def dismiss(hypothesis_id: int, session: SessionDep, settings: SettingsDep) -> None:
    HypothesisService(session, settings.thresholds).dismiss(hypothesis_id)
