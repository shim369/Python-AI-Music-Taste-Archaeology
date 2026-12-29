"""One request to Gemini, recorded with exactly what was sent (design §2.4)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from music_taste.database.models import AnalysisKind, AnalysisRun, RunStatus
from music_taste.services.gemini.client import JsonModel
from music_taste.services.gemini.errors import GeminiError, GeminiResponseError


def ask[T: BaseModel](
    session: Session,
    llm: JsonModel,
    payload: BaseModel,
    answer: type[T],
    *,
    system: str,
    prompt: str,
    schema: dict[str, Any],
    n_tracks: int,
    n_rated: int = 0,
) -> tuple[AnalysisRun, T]:
    """Sends the payload after the line `prompt` and validates the answer.

    The run is recorded also when it fails. The caller has to commit after a `GeminiError`
    for that record to stay.
    """
    run = AnalysisRun(
        kind=AnalysisKind.AI,
        status=RunStatus.ERROR,
        n_tracks=n_tracks,
        n_rated=n_rated,
        llm_payload=payload.model_dump(mode="json"),
        llm_model=llm.model,
    )
    session.add(run)
    try:
        run.llm_raw_response = llm.generate_json(
            system=system, prompt=f"{prompt}\n{payload.model_dump_json()}", schema=schema
        )
        parsed = answer.model_validate_json(run.llm_raw_response)
    except GeminiError as exc:
        run.error_message = str(exc)
        raise
    except ValidationError:
        run.error_message = "invalid JSON"
        raise GeminiResponseError(
            "Gemini の答えを読み取れませんでした。もう一度試してください。"
        ) from None
    run.status = RunStatus.OK
    return run, parsed
