from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.config import get_settings
from music_taste.database.models import AnalysisRun, RatingEvent, RunStatus

URL = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch, api: TestClient) -> Iterator[respx.Route]:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_MODEL", "test-model")
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        yield router.post(URL)


def stratum(start: str, end: str, tags: list[str], name: str = "静けさの秋") -> dict[str, Any]:
    return {"start": start, "end": end, "name": name, "description": "静かな曲。", "tags": tags}


def answer(*strata: dict[str, Any]) -> httpx.Response:
    text = json.dumps({"strata": strata}, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def fill(api: TestClient, months: dict[int, tuple[str, str]], n: int = 3) -> None:
    """In each month of 2026, n songs with one tag and one verdict."""
    for month, (tag, verdict) in months.items():
        tags = {t["name"]: t["id"] for t in api.get("/api/tags").json()}
        tag_id = tags.get(tag) or api.post("/api/tags", json={"name": tag}).json()["id"]
        for i in range(n):
            song = {"title": f"秘密の曲{month}-{i}", "artists": ["秘密の歌手"]}
            track = api.post("/api/tracks", json=song).json()["track"]["id"]
            api.post(
                f"/api/queue/{track}", json={"rating": {"verdict": verdict}, "tag_ids": [tag_id]}
            ).raise_for_status()
            with Session(get_engine()) as s, s.begin():
                when = datetime(2026, month, 10, tzinfo=UTC)
                s.execute(
                    update(RatingEvent)
                    .where(RatingEvent.track_id == track)
                    .values(occurred_at=when)
                )


def test_requires_login(client: TestClient) -> None:
    assert client.get("/api/strata").status_code == 401
    assert client.post("/api/strata/generate").status_code == 401


def test_names_layers_from_monthly_counts_only(api: TestClient, gemini: respx.Route) -> None:
    fill(api, {9: ("静か", "like"), 10: ("静か", "like"), 12: ("激しい", "like")})
    fill(api, {11: ("秘密の歌手", "like")}, n=1)  # too few songs, and an artist's name
    gemini.return_value = answer(
        stratum("2026-12", "2026-12", ["激しい", "静か"], "轟音の冬"),
        stratum("2026-09", "2026-10", ["静か"]),
    )
    before = api.get("/api/strata").json()
    assert (before["ready"], before["strata"]) == (True, [])

    state = api.post("/api/strata/generate").json()

    # In order, and only with tags that were liked at the time.
    assert [(s["start"], s["end"], s["name"], s["tags"]) for s in state["strata"]] == [
        ("2026-09", "2026-10", "静けさの秋", ["静か"]),
        ("2026-12", "2026-12", "轟音の冬", ["激しい"]),
    ]
    assert api.get("/api/strata").json() == state
    body = json.loads(gemini.calls.last.request.content)
    sent = json.loads(body["contents"][0]["parts"][0]["text"].split("\n", 1)[1])
    assert sent == before["payload"]
    assert sent["months"][0] == {
        "month": "2026-09",
        "n_rated": 3,
        "n_like": 3,
        "tags": [{"tag": "静か", "n_rated": 3, "n_like": 3}],
    }
    assert [m["month"] for m in sent["months"]] == ["2026-09", "2026-10", "2026-12"]
    assert "秘密" not in json.dumps(body, ensure_ascii=False)


def test_layers_that_do_not_fit_the_ratings_are_dropped(
    api: TestClient, gemini: respx.Route
) -> None:
    fill(api, {9: ("静か", "like"), 10: ("静か", "like"), 11: ("激しい", "dislike")})
    good = stratum("2026-09", "2026-10", ["静か"])
    gemini.return_value = answer(
        good,
        stratum("2026-10", "2026-11", ["静か"]),  # overlaps
        stratum("2026-11", "2026-11", ["激しい"]),  # was disliked
        stratum("2026-11", "2027-01", ["静か"]),  # unknown month
    )
    state = api.post("/api/strata/generate").json()
    assert [s["start"] for s in state["strata"]] == ["2026-09"]

    # An unusable or failed answer keeps the names there are.
    for response, code in (
        (answer(stratum("2026-11", "2026-11", ["激しい"])), "gemini_bad_response"),
        (httpx.Response(503), "gemini_unavailable"),
    ):
        gemini.return_value = response
        assert api.post("/api/strata/generate").json()["code"] == code
        assert api.get("/api/strata").json()["strata"] == state["strata"]

    gemini.return_value = answer({**good, "name": "別の名前"})
    [renamed] = api.post("/api/strata/generate").json()["strata"]
    assert renamed["name"] == "別の名前"
    with Session(get_engine()) as s:
        statuses = [r.status for r in s.scalars(select(AnalysisRun).order_by(AnalysisRun.id))]
    assert statuses == [RunStatus.OK, RunStatus.OK, RunStatus.ERROR, RunStatus.OK]


def test_one_month_is_not_enough(api: TestClient, gemini: respx.Route) -> None:
    fill(api, {9: ("静か", "like"), 10: ("激しい", "dislike")})
    assert api.get("/api/strata").json()["ready"] is False
    result = api.post("/api/strata/generate")
    assert (result.status_code, result.json()["code"]) == (409, "not_enough_months")
    assert not gemini.called
