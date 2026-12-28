from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient


def add(api: TestClient, title: str = "曲A", artists: list[str] | None = None) -> dict[str, Any]:
    response = api.post("/api/tracks", json={"title": title, "artists": artists or ["歌手A"]})
    assert response.status_code == 201, response.text
    track: dict[str, Any] = response.json()["track"]
    return track


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/tracks"),
        ("post", "/api/tracks"),
        ("get", "/api/tags"),
        ("get", "/api/queue"),
        ("get", "/api/analysis"),
        ("get", "/api/months"),
        ("get", "/api/export/tracks.csv"),
        ("get", "/api/spotify/status"),
        ("post", "/api/spotify/login"),
        ("get", "/api/spotify/callback?code=c&state=s"),
    ],
)
def test_every_route_requires_sign_in(client: TestClient, method: str, path: str) -> None:
    assert client.request(method, path, json={}).status_code == 401


def test_add_list_and_get_tracks(api: TestClient) -> None:
    track = add(api)

    assert track["title"] == "曲A"
    assert track["artists"] == ["歌手A"]
    assert track["verdict"] == "unrated"
    assert [t["id"] for t in api.get("/api/tracks").json()] == [track["id"]]
    assert api.get(f"/api/tracks/{track['id']}").json()["title"] == "曲A"


def test_duplicate_track_is_a_conflict(api: TestClient) -> None:
    first = add(api)

    response = api.post("/api/tracks", json={"title": "曲A", "artists": ["歌手A"]})

    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_track"
    assert response.json()["existing_track_id"] == first["id"]


def test_invalid_input_is_rejected(api: TestClient) -> None:
    assert api.post("/api/tracks", json={"title": "", "artists": []}).status_code == 422
    track = add(api)
    rating = {"verdict": "like", "score": 9}
    assert api.put(f"/api/tracks/{track['id']}/rating", json=rating).status_code == 422


def test_missing_track_is_not_found(api: TestClient) -> None:
    response = api.get("/api/tracks/999")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_rate_and_clear(api: TestClient) -> None:
    track = add(api)

    rated = api.put(
        f"/api/tracks/{track['id']}/rating",
        json={"verdict": "like", "score": 5, "comment": "サビがいい"},
    ).json()
    assert (rated["verdict"], rated["score"], rated["comment"]) == ("like", 5, "サビがいい")

    cleared = api.delete(f"/api/tracks/{track['id']}/rating").json()
    assert cleared["verdict"] == "unrated"


def test_filters(api: TestClient) -> None:
    liked = add(api, "好きな曲")
    add(api, "別の曲", ["歌手B"])
    api.put(f"/api/tracks/{liked['id']}/rating", json={"verdict": "like"})

    by_verdict = api.get("/api/tracks", params={"verdict": "like"}).json()
    by_text = api.get("/api/tracks", params={"q": "歌手b"}).json()

    assert [t["title"] for t in by_verdict] == ["好きな曲"]
    assert [t["title"] for t in by_text] == ["別の曲"]


def test_tags_crud_merge_and_assign(api: TestClient) -> None:
    track = add(api)
    a = api.post("/api/tags", json={"name": "疾走感"}).json()
    b = api.post("/api/tags", json={"name": "スピード感"}).json()
    assert api.post("/api/tags", json={"name": "疾走感"}).json()["code"] == "tag_conflict"

    tagged = api.put(
        f"/api/tracks/{track['id']}/tags", json={"tag_ids": [b["id"]], "reviewed": True}
    ).json()
    assert tagged["tags"] == ["スピード感"] and tagged["tags_reviewed"] is True

    merged = api.post(f"/api/tags/{b['id']}/merge", json={"target_id": a["id"]}).json()
    assert merged == {"id": a["id"], "name": "疾走感", "description": None, "track_count": 1}

    renamed = api.put(f"/api/tags/{a['id']}", json={"name": "勢い"}).json()
    assert renamed["name"] == "勢い"
    assert api.delete(f"/api/tags/{a['id']}").status_code == 204
    assert api.get("/api/tags").json() == []


def test_rating_queue(api: TestClient) -> None:
    first = add(api, "一曲目")
    second = add(api, "二曲目")
    tag = api.post("/api/tags", json={"name": "明るい"}).json()

    state = api.get("/api/queue").json()
    assert state["size"] == 2 and state["next"]["id"] == first["id"]
    assert api.get("/api/queue", params={"skip": first["id"]}).json()["next"]["id"] == second["id"]

    done = api.post(
        f"/api/queue/{first['id']}",
        json={"rating": {"verdict": "neutral", "score": 3}, "tag_ids": [tag["id"]]},
    ).json()
    assert done["verdict"] == "neutral" and done["tags"] == ["明るい"] and done["tags_reviewed"]
    assert api.get("/api/queue").json()["size"] == 1


def test_delete_track(api: TestClient) -> None:
    track = add(api)

    assert api.delete(f"/api/tracks/{track['id']}").status_code == 204
    assert api.get("/api/tracks").json() == []


def test_csv_export(api: TestClient) -> None:
    add(api)

    response = api.get("/api/export/tracks.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "曲A" in response.content.decode("utf-8-sig")
