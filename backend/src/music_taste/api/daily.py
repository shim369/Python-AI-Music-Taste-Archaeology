"""The record of the day on the home page."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.database.models import Verdict
from music_taste.services.daily.service import DailyRecord, DailyService, DailySong

router = APIRouter(
    prefix="/api/daily", tags=["daily"], dependencies=[Depends(require_login), Depends(song_names)]
)


class Answer(BaseModel):
    verdict: Literal[Verdict.LIKE, Verdict.NEUTRAL, Verdict.DISLIKE]


@router.get("")
def today(session: SessionDep, settings: SettingsDep) -> DailyRecord:
    return DailyService(session, settings.thresholds, settings.zone).today()


@router.put("/{track_id}")
def answer(track_id: int, data: Answer, session: SessionDep, settings: SettingsDep) -> DailySong:
    return DailyService(session, settings.thresholds, settings.zone).answer(track_id, data.verdict)
