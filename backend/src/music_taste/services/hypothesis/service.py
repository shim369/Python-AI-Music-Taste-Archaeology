"""Use cases for hypotheses: ask Gemini for new ones, check them, pick tracks from them."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from music_taste.config import AnalysisThresholds
from music_taste.database.models import (
    AnalysisKind,
    AnalysisRun,
    CheckVerdict,
    Hypothesis,
    HypothesisCheck,
    HypothesisSource,
    HypothesisStatus,
    RunStatus,
)
from music_taste.services.analysis.stats import Finding
from music_taste.services.gemini.client import JsonModel
from music_taste.services.gemini.errors import GeminiError, GeminiResponseError
from music_taste.services.gemini.payload import BuiltPayload, GeminiPayload, build_payload
from music_taste.services.hypothesis.picks import JudgedRule, Pick, pick_tracks
from music_taste.services.hypothesis.prompt import (
    MAX_HYPOTHESES,
    MAX_REVISIONS,
    SYSTEM,
    SYSTEM_REVISE,
    Claim,
    Draft,
    Drafts,
    FailedClaim,
    Outcome,
    RevisionPayload,
    clean_genres,
    output_schema,
    revision_prompt,
    user_prompt,
)
from music_taste.services.hypothesis.rules import Direction, Judgement, Metric, Rule, judge
from music_taste.services.library import LibraryService, NotFoundError, TagSummary, TrackSummary

_STATUS = {
    CheckVerdict.SUPPORTED: HypothesisStatus.SUPPORTED,
    CheckVerdict.NOT_SUPPORTED: HypothesisStatus.NOT_SUPPORTED,
    CheckVerdict.INCONCLUSIVE: HypothesisStatus.INCONCLUSIVE,
    CheckVerdict.NOT_EVALUABLE: HypothesisStatus.UNTESTED,
}


MIN_RATED = 3  # with reviewed tags, before Gemini is asked
MAX_TRIED = 50


class NotEnoughRatingsError(GeminiError):
    code = "not_enough_ratings"
    http_status = 409


class NotRefutedError(GeminiError):
    code = "not_refuted"
    http_status = 409


class HypothesisView(BaseModel):
    id: int
    title: str
    description: str
    uncertainty: str | None
    created_at: datetime
    tags: list[str]
    tag_ids: list[int]
    metric: Metric
    direction: Direction
    genres: list[str]
    # Calculated from today's ratings, not the state when the hypothesis was made.
    judgement: Judgement
    # Title of the refuted hypothesis that this one replaces.
    revised_from: str | None


class Preview(BaseModel):
    built: BuiltPayload
    # Rated tracks with reviewed tags still missing before Gemini can be asked.
    needed: int


class GenerateResult(BaseModel):
    created: int
    # Claims that already exist, dismissed ones included.
    known: int
    # Answers that named an unknown tag.
    dropped: int


class ReviseResult(GenerateResult):
    # New claims that the ratings refute already; they are not kept.
    refuted: int


@dataclass(frozen=True)
class _Library:
    tracks: list[TrackSummary]
    tags: list[TagSummary]

    @property
    def tag_names(self) -> dict[int, str]:
        return {t.id: t.name for t in self.tags}


class HypothesisService:
    def __init__(self, session: Session, thresholds: AnalysisThresholds) -> None:
        self._session = session
        self._t = thresholds

    # Reading --------------------------------------------------------------

    def preview(self) -> Preview:
        """Exactly what `generate` would send."""
        lib = self._load()
        return self._preview(lib)

    def list_active(self) -> list[HypothesisView]:
        active = self._active()
        if not active:
            return []
        lib = self._load()
        views = []
        titles = {row.id: row.title for row in self._rows(include_archived=True)}
        for row, rule in active:
            views.append(
                HypothesisView(
                    id=row.id,
                    title=row.title,
                    description=row.description,
                    uncertainty=row.uncertainty_note,
                    created_at=row.created_at,
                    tags=_names(rule, lib),
                    tag_ids=list(rule.tag_ids),
                    metric=rule.metric,
                    direction=rule.direction,
                    genres=list(rule.genres),
                    judgement=self._judge(rule, lib),
                    revised_from=titles.get(row.revised_from_id or 0),
                )
            )
        return views

    def pick(self, *, limit: int, skip: Collection[int]) -> list[Pick]:
        """The best unrated tracks other than the ones in `skip`."""
        lib = self._load()
        return pick_tracks(lib.tracks, self._rules(lib, self._active()), limit=limit, skip=skip)

    # Writing --------------------------------------------------------------

    def generate(self, llm: JsonModel) -> GenerateResult:
        """Ask Gemini and store what it proposes with a first check.

        The run is recorded with the payload that was sent, also when it fails. The caller
        has to commit after a `GeminiError` for that record to stay.
        """
        lib = self._load()
        preview = self._preview(lib)
        if preview.needed:
            raise NotEnoughRatingsError(
                f"仮説を立てるには、評価とタグ付けの済んだ曲があと{preview.needed}曲必要です。"
            )
        payload = preview.built.payload
        if not payload.tags:
            raise NotEnoughRatingsError(
                "仮説を立てるには、評価した曲にタグが1つ以上付いている必要があります。"
            )
        run, drafts = self._ask(
            llm,
            lib,
            payload,
            system=SYSTEM,
            prompt=user_prompt(payload),
            schema=output_schema(payload),
        )

        # Ratings may have changed since the last run: keep a history for the older ones.
        for row, rule in self._active():
            self._record_check(run, row, self._judge(rule, lib))

        stored = self._store(run, drafts[:MAX_HYPOTHESES], payload, lib)
        return GenerateResult(created=stored.created, known=stored.known, dropped=stored.dropped)

    def revise(self, hypothesis_id: int, llm: JsonModel) -> ReviseResult:
        """Replace a hypothesis that the ratings refute with new ones from Gemini.

        A proposal that today's ratings refute as well is not kept. The old hypothesis is
        archived once there is a new one. As with `generate`, commit after a `GeminiError`.
        """
        lib = self._load()
        found = next(((h, r) for h, r in self._active() if h.id == hypothesis_id), None)
        if found is None:
            raise NotFoundError(f"仮説が見つかりません: {hypothesis_id}")
        old, rule = found
        judgement = self._judge(rule, lib)
        if judgement.verdict is not CheckVerdict.NOT_SUPPORTED or judgement.comparison is None:
            raise NotRefutedError("この仮説は、いまの評価では外れていません。")

        stats = self._preview(lib).built.payload
        names = lib.tag_names
        sent = {t.tag for t in stats.tags}

        def claim(r: Rule) -> Claim | None:
            tags = [names.get(i, "") for i in r.tag_ids]
            if not sent.issuperset(tags):
                return None  # deleted, withheld or left out of the totals
            return Claim(tags=tags, metric=r.metric, direction=r.direction)

        failed = claim(rule)
        if failed is None:
            raise NotRefutedError("この仮説のタグは Gemini に送れないため、立て直せません。")
        no_difference = judgement.comparison.finding is Finding.NO_PRACTICAL_DIFFERENCE
        outcome = Outcome.NO_DIFFERENCE if no_difference else Outcome.OPPOSITE
        tried = [claim(r) for _, r in self._parsed(self._rows(include_archived=True))]
        payload = RevisionPayload(
            failed=FailedClaim(**failed.model_dump(), outcome=outcome),
            tried=[c for c in tried if c is not None][:MAX_TRIED],
            stats=stats,
        )
        run, drafts = self._ask(
            llm,
            lib,
            payload,
            system=SYSTEM_REVISE,
            prompt=revision_prompt(payload),
            schema=output_schema(stats, MAX_REVISIONS),
        )
        self._record_check(run, old, judgement)
        stored = self._store(run, drafts[:MAX_REVISIONS], stats, lib, replaces=old)
        if stored.created:
            old.status = HypothesisStatus.ARCHIVED
            self._session.flush()
        return stored

    def dismiss(self, hypothesis_id: int) -> None:
        """Hide a hypothesis. It is kept so that the same claim is not proposed again."""
        row = self._session.get(Hypothesis, hypothesis_id)
        if row is None:
            raise NotFoundError(f"仮説が見つかりません: {hypothesis_id}")
        row.status = HypothesisStatus.ARCHIVED
        self._session.flush()

    # Helpers --------------------------------------------------------------

    def _ask(
        self,
        llm: JsonModel,
        lib: _Library,
        payload: BaseModel,
        *,
        system: str,
        prompt: str,
        schema: dict[str, Any],
    ) -> tuple[AnalysisRun, list[Draft]]:
        """Sends one request and records it."""
        run = AnalysisRun(
            kind=AnalysisKind.AI,
            status=RunStatus.ERROR,
            n_tracks=len(lib.tracks),
            n_rated=sum(1 for t in lib.tracks if t.is_rated),
            llm_payload=payload.model_dump(mode="json"),
            llm_model=llm.model,
        )
        self._session.add(run)
        try:
            run.llm_raw_response = llm.generate_json(system=system, prompt=prompt, schema=schema)
            drafts = Drafts.model_validate_json(run.llm_raw_response).hypotheses
        except GeminiError as exc:
            run.error_message = str(exc)
            raise
        except ValidationError:
            run.error_message = "invalid JSON"
            raise GeminiResponseError(
                "Gemini の答えを読み取れませんでした。もう一度試してください。"
            ) from None
        run.status = RunStatus.OK
        return run, drafts

    def _store(
        self,
        run: AnalysisRun,
        drafts: Sequence[Draft],
        payload: GeminiPayload,
        lib: _Library,
        *,
        replaces: Hypothesis | None = None,
    ) -> ReviseResult:
        """Keeps the claims that are new, each with a first check."""
        ids = {t.tag: next(x.id for x in lib.tags if x.name == t.tag) for t in payload.tags}
        seen = {rule.key for _, rule in self._parsed(self._rows(include_archived=True))}
        created = known = dropped = refuted = 0
        for draft in drafts:
            names = list(dict.fromkeys(draft.tags))
            if any(name not in ids for name in names):
                dropped += 1
                continue
            rule = Rule(
                tag_ids=tuple(ids[name] for name in names),
                metric=draft.metric,
                direction=draft.direction,
                genres=clean_genres(draft.genres),
            )
            if rule.key in seen:
                known += 1
                continue
            seen.add(rule.key)
            judgement = self._judge(rule, lib)
            if replaces is not None and judgement.verdict is CheckVerdict.NOT_SUPPORTED:
                refuted += 1
                continue
            row = Hypothesis(
                source=HypothesisSource.AI,
                analysis_run=run,
                revised_from_id=replaces.id if replaces else None,
                title=draft.title,
                description=draft.description,
                uncertainty_note=draft.uncertainty or None,
                rule=rule.model_dump(mode="json"),
            )
            self._session.add(row)
            self._record_check(run, row, judgement)
            created += 1
        self._session.flush()
        return ReviseResult(created=created, known=known, dropped=dropped, refuted=refuted)

    def _load(self) -> _Library:
        library = LibraryService(self._session)
        return _Library(tracks=library.list_tracks(), tags=library.list_tags())

    def _preview(self, lib: _Library) -> Preview:
        built = build_payload(lib.tracks, lib.tags, self._t)
        # Too few to confirm anything, but enough for a first guess: the ratings that follow
        # settle it, and meanwhile the hypothesis already leads to songs.
        n = built.payload.all_tracks.n
        return Preview(built=built, needed=max(0, MIN_RATED - n))

    def _rules(self, lib: _Library, active: Sequence[tuple[Hypothesis, Rule]]) -> list[JudgedRule]:
        """The hypotheses, or single-tag tendencies while there are none."""
        if active:
            named = [(row.title, rule) for row, rule in active]
        else:
            named = [
                (
                    f"「{tag.name}」の曲を好きになりやすい",
                    Rule(tag_ids=(tag.id,), metric=Metric.LIKE_RATE, direction=Direction.HIGHER),
                )
                for tag in lib.tags
            ]
        return [
            JudgedRule(
                title=title,
                rule=rule,
                tag_names=tuple(_names(rule, lib)),
                judgement=self._judge(rule, lib),
            )
            for title, rule in named
        ]

    def _judge(self, rule: Rule, lib: _Library) -> Judgement:
        return judge(rule, lib.tracks, set(lib.tag_names), self._t)

    def _rows(self, *, include_archived: bool = False) -> Sequence[Hypothesis]:
        stmt = select(Hypothesis).order_by(Hypothesis.created_at.desc(), Hypothesis.id)
        if not include_archived:
            stmt = stmt.where(Hypothesis.status != HypothesisStatus.ARCHIVED)
        return self._session.scalars(stmt).all()

    def _active(self) -> list[tuple[Hypothesis, Rule]]:
        return self._parsed(self._rows())

    @staticmethod
    def _parsed(rows: Sequence[Hypothesis]) -> list[tuple[Hypothesis, Rule]]:
        parsed = []
        for row in rows:
            try:
                parsed.append((row, Rule.model_validate(row.rule)))
            except ValidationError:
                continue  # not a rule this version can check
        return parsed

    def _record_check(self, run: AnalysisRun, row: Hypothesis, judgement: Judgement) -> None:
        row.status = _STATUS[judgement.verdict]
        self._session.add(
            HypothesisCheck(
                hypothesis=row,
                analysis_run=run,
                verdict=judgement.verdict,
                result=judgement.model_dump(mode="json"),
            )
        )


def _names(rule: Rule, lib: _Library) -> list[str]:
    return [lib.tag_names.get(i, "（削除されたタグ）") for i in rule.tag_ids]
