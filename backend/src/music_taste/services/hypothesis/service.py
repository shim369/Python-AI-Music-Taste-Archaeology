"""Use cases for hypotheses: ask Gemini for new ones, check them, pick tracks from them."""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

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
from music_taste.services.gemini.client import JsonModel
from music_taste.services.gemini.errors import GeminiError, GeminiResponseError
from music_taste.services.gemini.payload import BuiltPayload, build_payload
from music_taste.services.hypothesis.picks import JudgedRule, Pick, pick_tracks
from music_taste.services.hypothesis.prompt import (
    MAX_HYPOTHESES,
    SYSTEM,
    Drafts,
    clean_genres,
    output_schema,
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


class NotEnoughRatingsError(GeminiError):
    code = "not_enough_ratings"
    http_status = 409


class HypothesisView(BaseModel):
    id: int
    title: str
    description: str
    uncertainty: str | None
    created_at: datetime
    tags: list[str]
    metric: Metric
    direction: Direction
    genres: list[str]
    # Calculated from today's ratings, not the state when the hypothesis was made.
    judgement: Judgement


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


class PicksReport(BaseModel):
    picks: list[Pick]
    # False: there are no hypotheses yet, so single-tag tendencies were used instead.
    from_hypotheses: bool
    notes: list[str]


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
        lib = self._load()
        views = []
        for row, rule in self._active():
            views.append(
                HypothesisView(
                    id=row.id,
                    title=row.title,
                    description=row.description,
                    uncertainty=row.uncertainty_note,
                    created_at=row.created_at,
                    tags=_names(rule, lib),
                    metric=rule.metric,
                    direction=rule.direction,
                    genres=list(rule.genres),
                    judgement=self._judge(rule, lib),
                )
            )
        return views

    def picks(self) -> PicksReport:
        lib = self._load()
        active = self._active()
        picks = pick_tracks(lib.tracks, self._rules(lib, active))
        return PicksReport(
            picks=picks, from_hypotheses=bool(active), notes=[] if picks else _why_empty(lib)
        )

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
            run.llm_raw_response = llm.generate_json(
                system=SYSTEM, prompt=user_prompt(payload), schema=output_schema(payload)
            )
            drafts = Drafts.model_validate_json(run.llm_raw_response).hypotheses[:MAX_HYPOTHESES]
        except GeminiError as exc:
            run.error_message = str(exc)
            raise
        except ValidationError:
            run.error_message = "invalid JSON"
            raise GeminiResponseError(
                "Gemini の答えを読み取れませんでした。もう一度試してください。"
            ) from None
        run.status = RunStatus.OK

        # Ratings may have changed since the last run: keep a history for the older ones.
        for row, rule in self._active():
            self._record_check(run, row, self._judge(rule, lib))

        ids = {t.tag: next(x.id for x in lib.tags if x.name == t.tag) for t in payload.tags}
        seen = {rule.key for _, rule in self._parsed(self._rows(include_archived=True))}
        created = known = dropped = 0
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
            row = Hypothesis(
                source=HypothesisSource.AI,
                analysis_run=run,
                title=draft.title,
                description=draft.description,
                uncertainty_note=draft.uncertainty or None,
                rule=rule.model_dump(mode="json"),
            )
            self._session.add(row)
            self._record_check(run, row, self._judge(rule, lib))
            created += 1
        self._session.flush()
        return GenerateResult(created=created, known=known, dropped=dropped)

    def dismiss(self, hypothesis_id: int) -> None:
        """Hide a hypothesis. It is kept so that the same claim is not proposed again."""
        row = self._session.get(Hypothesis, hypothesis_id)
        if row is None:
            raise NotFoundError(f"仮説が見つかりません: {hypothesis_id}")
        row.status = HypothesisStatus.ARCHIVED
        self._session.flush()

    # Helpers --------------------------------------------------------------

    def _load(self) -> _Library:
        library = LibraryService(self._session)
        return _Library(tracks=library.list_tracks(), tags=library.list_tags())

    def _preview(self, lib: _Library) -> Preview:
        built = build_payload(lib.tracks, lib.tags, self._t)
        # A comparison needs two groups, so ask for enough tracks to fill both.
        n = built.payload.all_tracks.n
        return Preview(built=built, needed=max(0, self._t.min_group_size * 2 - n))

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


def _why_empty(lib: _Library) -> list[str]:
    if not any(not t.is_rated for t in lib.tracks):
        return ["評価待ちの曲がありません。Spotify から曲を取り込むと、そこから選びます。"]
    if not any(t.is_rated and t.tags_reviewed for t in lib.tracks):
        return ["評価とタグ付けの済んだ曲がまだありません。何曲か評価すると選べるようになります。"]
    return [
        "いまの仮説に合う評価待ちの曲は見つかりませんでした。"
        "評価とタグが増えると、アーティストの傾向からも選べるようになります。"
    ]
