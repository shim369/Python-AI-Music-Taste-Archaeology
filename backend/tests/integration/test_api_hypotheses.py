from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.config import AnalysisThresholds, get_settings
from music_taste.database.models import AnalysisRun, HypothesisCheck, RunStatus
from music_taste.services.hypothesis.picks import Pick
from music_taste.services.hypothesis.service import HypothesisService
from music_taste.services.library import LibraryService

URL = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
KEY = "test-gemini-key"


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch, api: TestClient) -> Iterator[respx.Route]:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", KEY)
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_MODEL", "test-model")
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        yield router.post(URL)


def draft(**changes: Any) -> dict[str, Any]:
    return {
        "title": "哀愁のある曲を好きになりやすい",
        "description": "哀愁のある曲で好きの割合が高いためです。",
        "uncertainty": "曲数がまだ少なめです。",
        "tags": ["哀愁"],
        "metric": "like_rate",
        "direction": "higher",
        "genres": ["Shoegaze", 'bad" artist:"x'],
        **changes,
    }


def answer(*drafts: dict[str, Any]) -> httpx.Response:
    text = json.dumps({"hypotheses": list(drafts)}, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def add(api: TestClient, title: str, artist: str) -> int:
    response = api.post("/api/tracks", json={"title": title, "artists": [artist]})
    track_id: int = response.json()["track"]["id"]
    return track_id


def fill(api: TestClient, n: int = 6) -> int:
    """n liked tracks with the tag, n disliked ones without; returns the tag's ID."""
    tag: int = api.post("/api/tags", json={"name": "哀愁"}).json()["id"]
    for i in range(n):
        liked, other = add(api, f"好きな曲{i}", "歌手A"), add(api, f"別の曲{i}", "歌手B")
        api.post(
            f"/api/queue/{liked}", json={"rating": {"verdict": "like"}, "tag_ids": [tag]}
        ).raise_for_status()
        api.post(
            f"/api/queue/{other}", json={"rating": {"verdict": "dislike"}, "tag_ids": []}
        ).raise_for_status()
    return tag


def tag_waiting(track_id: int, tag_id: int) -> None:
    """A tag set before the song is rated, as after importing a song and sorting it."""
    with Session(get_engine()) as s:
        LibraryService(s).set_track_tags(track_id, [tag_id])
        s.commit()


def picks() -> list[Pick]:
    with Session(get_engine()) as s:
        return HypothesisService(s, AnalysisThresholds()).pick(limit=10, skip=())


def test_requires_login(client: TestClient) -> None:
    for method, path in (
        ("GET", "/api/hypotheses"),
        ("POST", "/api/hypotheses/generate"),
        ("POST", "/api/hypotheses/1/revise"),
        ("DELETE", "/api/hypotheses/1"),
    ):
        assert client.request(method, path).status_code == 401


def test_generates_checks_and_picks(api: TestClient, gemini: respx.Route) -> None:
    tag = fill(api)
    waiting = add(api, "まだ聴いていない曲", "歌手A")
    tag_waiting(waiting, tag)
    gemini.return_value = answer(draft(), draft(tags=["知らないタグ"]))

    preview = api.get("/api/hypotheses").json()["preview"]["built"]["payload"]
    result = api.post("/api/hypotheses/generate")

    assert result.json() == {"created": 1, "known": 0, "dropped": 1}
    request = gemini.calls.last.request
    assert request.headers["x-goog-api-key"] == KEY
    assert KEY not in str(request.url)
    body = json.loads(request.content)
    prompt = body["contents"][0]["parts"][0]["text"]
    # What was previewed is what is sent, and it names no music.
    assert json.loads(prompt.split("\n", 1)[1]) == preview
    whole = request.content.decode() + json.dumps(body, ensure_ascii=False)
    for private in ("歌手A", "歌手B", "好きな曲", "別の曲", "まだ聴いていない曲"):
        assert private not in whole

    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    assert hypothesis["judgement"]["verdict"] == "supported"
    assert (hypothesis["judgement"]["value_with"], hypothesis["judgement"]["value_without"]) == (
        1,
        0,
    )
    assert hypothesis["genres"] == ["shoegaze"]

    [pick] = picks()
    assert (pick.track.id, pick.basis) == (waiting, "supported")

    with Session(get_engine()) as s:
        run = s.scalars(select(AnalysisRun)).one()
        assert run.status is RunStatus.OK
        assert run.llm_payload == preview
        assert len(s.scalars(select(HypothesisCheck)).all()) == 1


def test_the_same_claim_is_not_added_again_even_after_dismissing(
    api: TestClient, gemini: respx.Route
) -> None:
    fill(api)
    gemini.return_value = answer(draft())
    api.post("/api/hypotheses/generate")
    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]

    assert api.delete(f"/api/hypotheses/{hypothesis['id']}").status_code == 204
    assert api.get("/api/hypotheses").json()["hypotheses"] == []
    again = api.post("/api/hypotheses/generate").json()

    assert again == {"created": 0, "known": 1, "dropped": 0}
    assert api.get("/api/hypotheses").json()["hypotheses"] == []
    assert api.delete("/api/hypotheses/999").status_code == 404


def test_a_deleted_tag_makes_the_hypothesis_uncheckable(
    api: TestClient, gemini: respx.Route
) -> None:
    tag = fill(api)
    gemini.return_value = answer(draft())
    api.post("/api/hypotheses/generate")
    api.delete(f"/api/tags/{tag}")

    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    assert hypothesis["judgement"]["verdict"] == "not_evaluable"
    assert picks() == []


@pytest.mark.parametrize(
    ("response", "status", "code"),
    [
        (httpx.Response(429), 429, "gemini_rate_limited"),
        (httpx.Response(400), 502, "gemini_rejected"),
        (httpx.Response(404), 502, "gemini_rejected"),
        (httpx.Response(503), 502, "gemini_unavailable"),
        (httpx.Response(200, json={"candidates": []}), 502, "gemini_bad_response"),
        (httpx.Response(200, text="not json"), 502, "gemini_bad_response"),
        (answer({"title": "項目が足りない"}), 502, "gemini_bad_response"),
    ],
)
def test_failures_are_reported_and_recorded(
    api: TestClient, gemini: respx.Route, response: httpx.Response, status: int, code: str
) -> None:
    fill(api, 5)
    gemini.return_value = response

    result = api.post("/api/hypotheses/generate")

    assert (result.status_code, result.json()["code"]) == (status, code)
    assert KEY not in result.text
    with Session(get_engine()) as s:
        run = s.scalars(select(AnalysisRun)).one()
        assert run.status is RunStatus.ERROR
        assert run.error_message


def test_a_timeout_is_reported(api: TestClient, gemini: respx.Route) -> None:
    fill(api, 5)
    gemini.side_effect = httpx.ReadTimeout("slow")
    assert api.post("/api/hypotheses/generate").json()["code"] == "gemini_unavailable"


def test_too_few_ratings_ask_nothing_of_gemini(api: TestClient, gemini: respx.Route) -> None:
    fill(api, 1)

    result = api.post("/api/hypotheses/generate")

    assert (result.status_code, result.json()["code"]) == (409, "not_enough_ratings")
    assert api.get("/api/hypotheses").json()["preview"]["needed"] == 1
    assert not gemini.called


def test_without_a_key_tracks_are_still_picked_from_tag_tendencies(api: TestClient) -> None:
    tag = fill(api)
    waiting = add(api, "まだ聴いていない曲", "歌手A")
    tag_waiting(waiting, tag)

    assert api.get("/api/hypotheses").json()["gemini_enabled"] is False
    result = api.post("/api/hypotheses/generate")
    assert (result.status_code, result.json()["code"]) == (503, "gemini_not_configured")

    assert [p.track.id for p in picks()] == [waiting]


def refuted(api: TestClient, gemini: respx.Route) -> int:
    """A hypothesis about 夜 that the ratings contradict; 哀愁 is what the liked songs share."""
    fill(api)
    night: int = api.post("/api/tags", json={"name": "夜"}).json()["id"]
    for track in api.get("/api/tracks", params={"q": "別の曲"}).json():
        api.put(f"/api/tracks/{track['id']}/tags", json={"tag_ids": [night]}).raise_for_status()
    gemini.return_value = answer(draft(title="夜の曲を好きになりやすい", tags=["夜"]))
    api.post("/api/hypotheses/generate").raise_for_status()
    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    assert hypothesis["judgement"]["verdict"] == "not_supported"
    hypothesis_id: int = hypothesis["id"]
    return hypothesis_id


def test_a_refuted_hypothesis_is_replaced(api: TestClient, gemini: respx.Route) -> None:
    old = refuted(api, gemini)
    gemini.return_value = answer(
        draft(), draft(tags=["夜"]), draft(tags=["哀愁"], direction="lower")
    )

    result = api.post(f"/api/hypotheses/{old}/revise")

    # The old claim again, and one that the ratings refute as well, are not kept.
    assert result.json() == {"created": 1, "known": 1, "dropped": 0, "refuted": 1}
    [new] = api.get("/api/hypotheses").json()["hypotheses"]
    assert (new["tags"], new["revised_from"]) == (["哀愁"], "夜の曲を好きになりやすい")
    assert new["judgement"]["verdict"] == "supported"

    whole = json.dumps(json.loads(gemini.calls.last.request.content), ensure_ascii=False)
    for private in ("歌手A", "歌手B", "好きな曲", "別の曲"):
        assert private not in whole
    with Session(get_engine()) as s:
        run = s.scalars(select(AnalysisRun).order_by(AnalysisRun.id.desc())).first()
        assert run is not None
        assert run.llm_payload is not None
        claim = {"tags": ["夜"], "metric": "like_rate", "direction": "higher"}
        assert run.llm_payload["failed"] == {**claim, "outcome": "opposite"}
        assert run.llm_payload["tried"] == [claim]
        assert set(run.llm_payload) == {"failed", "tried", "stats"}


def test_the_refuted_hypothesis_stays_until_there_is_a_new_one(
    api: TestClient, gemini: respx.Route
) -> None:
    old = refuted(api, gemini)
    for response in (answer(), httpx.Response(503)):
        gemini.return_value = response
        api.post(f"/api/hypotheses/{old}/revise")
        assert [h["id"] for h in api.get("/api/hypotheses").json()["hypotheses"]] == [old]


def test_only_a_refuted_hypothesis_can_be_revised(api: TestClient, gemini: respx.Route) -> None:
    fill(api)
    gemini.return_value = answer(draft())
    api.post("/api/hypotheses/generate")
    [hypothesis] = api.get("/api/hypotheses").json()["hypotheses"]
    calls = gemini.call_count

    result = api.post(f"/api/hypotheses/{hypothesis['id']}/revise")

    assert (result.status_code, result.json()["code"]) == (409, "not_refuted")
    assert api.post("/api/hypotheses/999/revise").status_code == 404
    assert gemini.call_count == calls
