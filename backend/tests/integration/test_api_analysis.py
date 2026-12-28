from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.database.models import RatingEvent


def add_rated(api: TestClient, title: str, verdict: str, score: int | None = None) -> int:
    track_id: int = api.post("/api/tracks", json={"title": title, "artists": ["歌手"]}).json()[
        "track"
    ]["id"]
    api.put(f"/api/tracks/{track_id}/rating", json={"verdict": verdict, "score": score})
    return track_id


def move_first_rating(track_id: int, when: datetime) -> None:
    with Session(get_engine()) as s, s.begin():
        s.execute(
            update(RatingEvent).where(RatingEvent.track_id == track_id).values(occurred_at=when)
        )


def test_report_on_an_empty_library(api: TestClient) -> None:
    report = api.get("/api/analysis").json()

    assert report["data_quality"]["n_tracks"] == 0
    assert report["monthly"] == []


def test_report_includes_months(api: TestClient) -> None:
    a = add_rated(api, "曲A", "like", 5)
    b = add_rated(api, "曲B", "dislike", 1)
    c = add_rated(api, "曲C", "like", 4)
    move_first_rating(a, datetime(2026, 10, 5, tzinfo=UTC))
    move_first_rating(b, datetime(2026, 10, 20, tzinfo=UTC))
    # 2026-11-30 20:00 UTC is already December in Tokyo.
    move_first_rating(c, datetime(2026, 11, 30, 20, tzinfo=UTC))

    months = api.get("/api/months").json()

    assert [m["month"] for m in months] == ["2026-10", "2026-11", "2026-12"]
    october, november, december = months
    assert (october["n_like"], october["n_dislike"], october["like_rate"]["rate"]) == (1, 1, 0.5)
    assert october["mean_score"]["mean"] == 3.0
    assert november["like_rate"]["n"] == 0 and november["track_ids"] == []
    assert december["track_ids"] == [c]
    assert api.get("/api/analysis").json()["monthly"] == months


def test_month_detail_lists_tracks_with_the_verdict_counted_then(api: TestClient) -> None:
    a = add_rated(api, "曲A", "like")
    move_first_rating(a, datetime(2026, 10, 5, tzinfo=UTC))
    api.put(f"/api/tracks/{a}/rating", json={"verdict": "dislike"})  # changed later

    detail = api.get("/api/months/2026-10").json()

    assert detail["summary"]["n_like"] == 1
    [entry] = detail["tracks"]
    assert entry["track"]["id"] == a
    assert entry["verdict_then"] == "like"
    assert entry["track"]["verdict"] == "dislike"


def test_month_detail_errors(api: TestClient) -> None:
    assert api.get("/api/months/2026-13").status_code == 422
    assert api.get("/api/months/2020-01").status_code == 404
