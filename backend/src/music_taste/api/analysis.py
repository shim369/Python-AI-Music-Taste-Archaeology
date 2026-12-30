"""The taste report and the monthly view (the jukebox)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from music_taste.api.deps import SessionDep, SettingsDep, require_login, song_names
from music_taste.database.models import Verdict
from music_taste.services.analysis import AnalysisService, TasteReport
from music_taste.services.analysis.report import MonthlyTaste
from music_taste.services.library import LibraryService, TrackSummary

router = APIRouter(
    prefix="/api", tags=["analysis"], dependencies=[Depends(require_login), Depends(song_names)]
)

_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


class MonthTrack(BaseModel):
    track: TrackSummary
    # The verdict counted for this month; `track.verdict` is today's, which may differ.
    verdict_then: Verdict


class MonthDetail(BaseModel):
    summary: MonthlyTaste
    tracks: list[MonthTrack]


@router.get("/analysis")
def analysis(session: SessionDep, settings: SettingsDep) -> TasteReport:
    return AnalysisService(session, settings.thresholds, settings.zone).build_report()


@router.get("/months")
def months(session: SessionDep, settings: SettingsDep) -> list[MonthlyTaste]:
    return AnalysisService(session, settings.thresholds, settings.zone).build_report().monthly


@router.get("/months/{month}")
def month_detail(month: str, session: SessionDep, settings: SettingsDep) -> MonthDetail:
    if not _MONTH.fullmatch(month):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, detail="月は YYYY-MM で指定します。"
        )
    service = AnalysisService(session, settings.thresholds, settings.zone)
    summary = next((m for m in service.build_report().monthly if m.month == month), None)
    if summary is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="この月の評価はありません。")
    verdicts = service.first_verdicts()
    tracks = {t.id: t for t in LibraryService(session).list_tracks()}
    return MonthDetail(
        summary=summary,
        tracks=[
            MonthTrack(track=tracks[i], verdict_then=verdicts[i])
            for i in summary.track_ids
            if i in tracks
        ],
    )
