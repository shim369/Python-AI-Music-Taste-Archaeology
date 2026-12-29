from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.api.deps import get_engine
from music_taste.config import get_settings
from music_taste.database.models import AnalysisRun, RunStatus

URL = "https://generativelanguage.googleapis.com/v1beta/models/test-model:generateContent"
PATH = "/api/tag-suggestions"


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch, api: TestClient) -> Iterator[respx.Route]:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_MODEL", "test-model")
    get_settings.cache_clear()
    with respx.mock(assert_all_mocked=True, assert_all_called=False) as router:
        yield router.post(URL)


def answer(*tags: str) -> httpx.Response:
    text = json.dumps({"tags": tags}, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def add(api: TestClient, title: str = "青い鳥 (feat. Guest)", artist: str = "Air") -> int:
    response = api.post(
        "/api/tracks", json={"title": title, "artists": [artist], "album": "幕開け"}
    )
    track_id: int = response.json()["track"]["id"]
    return track_id


def tag(api: TestClient, name: str) -> int:
    tag_id: int = api.post("/api/tags", json={"name": name}).json()["id"]
    return tag_id


def runs() -> list[AnalysisRun]:
    with Session(get_engine()) as s:
        return list(s.scalars(select(AnalysisRun)).all())


def test_requires_login(client: TestClient) -> None:
    assert client.get(PATH).status_code == 401
    assert client.post(PATH, json={"track_id": 1, "comment": "静か"}).status_code == 401


def test_prefers_known_tags_and_sends_only_comment_and_tag_names(
    api: TestClient, gemini: respx.Route
) -> None:
    track = add(api)
    night, _ = tag(api, "夜に聴く"), tag(api, "Air")
    gemini.return_value = answer("夜に聴く", "#声が近い", "声が近い", "Airみたい", "長" * 21)

    result = api.post(PATH, json={"track_id": track, "comment": " 夜の道で聴きたい。声が近い "})

    assert result.json() == {"known": [night], "new": ["声が近い"]}
    body = json.loads(gemini.calls.last.request.content)
    sent = json.loads(body["contents"][0]["parts"][0]["text"].split("\n", 1)[1])
    # The tag named after an artist stays here.
    assert sent == {"comment": "夜の道で聴きたい。声が近い", "existing_tags": ["夜に聴く"]}
    whole = json.dumps(body, ensure_ascii=False)
    for private in ("青い鳥", "Air", "Guest", "幕開け"):
        assert private not in whole
    # Suggesting changes nothing.
    assert api.get(f"/api/tracks/{track}").json()["tags"] == []
    assert len(api.get("/api/tags").json()) == 2
    [run] = runs()
    assert (run.status, run.llm_payload) == (RunStatus.OK, sent)


@pytest.mark.parametrize(
    "comment",
    [
        "青い鳥は夜に合う",
        "ＡＩＲらしい音",
        "幕開けの中で一番",
        "となりの歌手に似ている",
        "遠い国の歌を思い出す",
        "https://open.spotify.com/track/abc の続き",
    ],
)
def test_a_comment_that_names_music_is_never_sent(
    api: TestClient, gemini: respx.Route, comment: str
) -> None:
    track = add(api)
    add(api, title="遠い国の歌", artist="となりの歌手")

    result = api.post(PATH, json={"track_id": track, "comment": comment})

    assert (result.status_code, result.json()["code"]) == (422, "comment_not_sendable")
    assert not gemini.called
    assert runs() == []


def test_everyday_words_are_not_taken_for_names(api: TestClient, gemini: respx.Route) -> None:
    track = add(api)
    add(api, title="夜", artist="歌手B")
    gemini.return_value = answer()

    result = api.post(PATH, json={"track_id": track, "comment": "夜の fairy tale みたい"})

    assert result.json() == {"known": [], "new": []}


def test_a_failed_request_is_recorded(api: TestClient, gemini: respx.Route) -> None:
    track = add(api)
    for response, code in (
        (httpx.Response(429), "gemini_rate_limited"),
        (
            httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "x"}]}}]}),
            "gemini_bad_response",
        ),
    ):
        gemini.return_value = response
        assert api.post(PATH, json={"track_id": track, "comment": "静か"}).json()["code"] == code
    assert [run.status for run in runs()] == [RunStatus.ERROR, RunStatus.ERROR]


def test_bad_input_and_missing_configuration(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MUSIC_TASTE_GEMINI_API_KEY", "")
    get_settings.cache_clear()
    track = add(api)
    assert api.get(PATH).json() == {"gemini_enabled": False}
    assert api.post(PATH, json={"track_id": track, "comment": "  "}).status_code == 422
    result = api.post(PATH, json={"track_id": track, "comment": "静か"})
    assert result.json()["code"] == "gemini_not_configured"
