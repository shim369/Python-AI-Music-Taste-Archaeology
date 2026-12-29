"""Minimal httpx client for Gemini structured output.

Uses `generateContent`: it is fully supported and stateless, so Google keeps no
conversation for this app (the Interactions API stores requests by default).
The key travels in a header, never in the URL, so it cannot end up in request logs.
"""

from __future__ import annotations

import re
from typing import Any, Protocol

import httpx

from music_taste.config import Settings
from music_taste.services.gemini.errors import (
    GeminiNotConfiguredError,
    GeminiRateLimitError,
    GeminiRejectedError,
    GeminiResponseError,
    GeminiUnavailableError,
)

API_BASE = "https://generativelanguage.googleapis.com/v1beta"
# The Vercel function stops after 60 seconds; leave room to store the outcome.
TIMEOUT = httpx.Timeout(45.0, connect=5.0)
_MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class JsonModel(Protocol):
    """What the hypothesis service needs from an LLM."""

    @property
    def model(self) -> str: ...

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> str: ...


class GeminiClient:
    def __init__(self, *, api_key: str, model: str, http: httpx.Client) -> None:
        self.model = model.removeprefix("models/")
        if not _MODEL.fullmatch(self.model):
            raise GeminiRejectedError("MUSIC_TASTE_GEMINI_MODEL のモデル名が正しくありません。")
        self._api_key = api_key
        self._http = http

    def generate_json(self, *, system: str, prompt: str, schema: dict[str, Any]) -> str:
        """The model's JSON text; the caller parses and validates it."""
        try:
            response = self._http.post(
                f"{API_BASE}/models/{self.model}:generateContent",
                headers={"x-goog-api-key": self._api_key},
                json={
                    "systemInstruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {
                        "responseMimeType": "application/json",
                        "responseSchema": schema,
                    },
                },
            )
        except httpx.TransportError:
            raise GeminiUnavailableError(
                "Gemini に接続できませんでした（タイムアウトまたは通信エラー）。"
            ) from None
        _raise_for_status(response.status_code)
        return _output_text(response)


def _raise_for_status(status: int) -> None:
    if status == 429:
        raise GeminiRateLimitError(
            "Gemini の利用上限に達しました。時間をおいて、もう一度試してください。"
        )
    if status == 404:
        raise GeminiRejectedError(
            "Gemini のモデルが見つかりません。MUSIC_TASTE_GEMINI_MODEL を確かめてください。"
        )
    if status in (400, 401, 403):
        raise GeminiRejectedError(
            f"Gemini がリクエストを受け付けませんでした（{status}）。API キーとモデル名を"
            "確かめてください。"
        )
    if status >= 500:
        raise GeminiUnavailableError(f"Gemini が一時的に利用できません（{status}）。")
    if status >= 300:
        raise GeminiUnavailableError(f"Gemini から想定外の応答がありました（{status}）。")


def _output_text(response: httpx.Response) -> str:
    try:
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        text = ""
    if not text:
        raise GeminiResponseError("Gemini から答えが返りませんでした。もう一度試してください。")
    return text


def open_gemini(settings: Settings, http: httpx.Client) -> GeminiClient:
    if settings.gemini_api_key is None or not settings.gemini_model:
        raise GeminiNotConfiguredError
    return GeminiClient(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_model,
        http=http,
    )
