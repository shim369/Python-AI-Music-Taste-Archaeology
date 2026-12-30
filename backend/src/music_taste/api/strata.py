"""Names for the layers of taste, worded by Gemini. Shown on the jukebox."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.api.errors import error_response
from music_taste.config import Settings
from music_taste.services.analysis import AnalysisService
from music_taste.services.gemini.client import TIMEOUT, open_gemini
from music_taste.services.gemini.errors import GeminiError
from music_taste.services.strata.service import StrataPayload, StrataService, StratumView

router = APIRouter(
    prefix="/api", tags=["strata"], dependencies=[Depends(require_login), Depends(song_names)]
)


class StrataState(BaseModel):
    gemini_enabled: bool
    # Whether there are enough months to ask Gemini.
    ready: bool
    # Exactly what the next request sends to Gemini.
    payload: StrataPayload
    strata: list[StratumView]


def _service(session: Session, settings: Settings) -> StrataService:
    return StrataService(session, AnalysisService(session, settings.thresholds, settings.zone))


def _state(service: StrataService, settings: Settings) -> StrataState:
    payload = service.payload()
    return StrataState(
        gemini_enabled=settings.gemini_enabled,
        ready=payload.ready,
        payload=payload,
        strata=service.list(),
    )


@router.get("/strata")
def list_strata(session: SessionDep, settings: SettingsDep) -> StrataState:
    return _state(_service(session, settings), settings)


@router.post("/strata/generate", response_model=None)
def generate(session: SessionDep, settings: SettingsDep) -> StrataState | JSONResponse:
    service = _service(session, settings)
    try:
        with httpx.Client(timeout=TIMEOUT) as http:
            service.generate(open_gemini(settings, http))
    except GeminiError as exc:
        # Returned, not raised: the session then commits the record of the failed run.
        return error_response(exc.http_status, exc.code, str(exc))
    return _state(service, settings)
