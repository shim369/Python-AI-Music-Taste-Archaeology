"""ORM models.

Spotify-derived metadata (Artist, Album, Track) records its origin in
`metadata_source`. Everything the user enters (ratings, tags, comments,
hypotheses) lives in separate tables.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from music_taste.database.base import Base, UTCDateTime, utc_now


class MetadataSource(enum.StrEnum):
    MANUAL = "manual"
    SPOTIFY = "spotify"


class TrackOriginKind(enum.StrEnum):
    SEARCH = "search"
    SAVED = "saved"
    TOP_SHORT = "top_short"
    TOP_MEDIUM = "top_medium"
    TOP_LONG = "top_long"
    RECENT = "recent"
    MANUAL = "manual"


class Verdict(enum.StrEnum):
    LIKE = "like"
    NEUTRAL = "neutral"
    DISLIKE = "dislike"
    UNRATED = "unrated"


class AnalysisKind(enum.StrEnum):
    STATS = "stats"
    AI = "ai"
    RECHECK = "recheck"


class RunStatus(enum.StrEnum):
    OK = "ok"
    ERROR = "error"


class HypothesisSource(enum.StrEnum):
    AI = "ai"
    USER = "user"


class HypothesisStatus(enum.StrEnum):
    UNTESTED = "untested"
    SUPPORTED = "supported"
    NOT_SUPPORTED = "not_supported"
    INCONCLUSIVE = "inconclusive"
    ARCHIVED = "archived"


class CheckVerdict(enum.StrEnum):
    SUPPORTED = "supported"
    NOT_SUPPORTED = "not_supported"
    INCONCLUSIVE = "inconclusive"
    NOT_EVALUABLE = "not_evaluable"


class EvidenceStance(enum.StrEnum):
    SUPPORT = "support"
    COUNTER = "counter"


class EvidenceOrigin(enum.StrEnum):
    AI_CLAIM = "ai_claim"
    COMPUTED = "computed"


def _enum(cls: type[enum.StrEnum], name: str) -> Enum:
    # The CHECK constraint is declared separately via _enum_check: letting Enum create
    # it makes Alembic autogenerate emit duplicate constraints.
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=False,
        validate_strings=True,
        values_callable=lambda members: [m.value for m in members],
        length=32,
    )


def _enum_check(column: str, cls: type[enum.StrEnum]) -> CheckConstraint:
    allowed = ", ".join(f"'{m.value}'" for m in cls)
    return CheckConstraint(f"{column} IN ({allowed})", name=f"{column}_allowed")


# --- Music metadata -------------------------------------------------------


class Artist(Base):
    __tablename__ = "artists"
    __table_args__ = (_enum_check("metadata_source", MetadataSource),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(500))
    normalized_name: Mapped[str] = mapped_column(String(500), index=True)
    spotify_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    metadata_source: Mapped[MetadataSource] = mapped_column(
        _enum(MetadataSource, "metadata_source")
    )
    spotify_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    track_links: Mapped[list[TrackArtist]] = relationship(
        back_populates="artist", cascade="all, delete-orphan", passive_deletes=True
    )


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (_enum_check("metadata_source", MetadataSource),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    spotify_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    image_url: Mapped[str | None] = mapped_column(String(1000))
    release_date: Mapped[str | None] = mapped_column(String(10))
    metadata_source: Mapped[MetadataSource] = mapped_column(
        _enum(MetadataSource, "metadata_source")
    )
    spotify_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    tracks: Mapped[list[Track]] = relationship(back_populates="album")


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (_enum_check("metadata_source", MetadataSource),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(500))
    normalized_key: Mapped[str] = mapped_column(String(1000), unique=True)
    album_id: Mapped[int | None] = mapped_column(
        ForeignKey("albums.id", ondelete="SET NULL"), index=True
    )
    spotify_id: Mapped[str | None] = mapped_column(String(64), unique=True)
    spotify_url: Mapped[str | None] = mapped_column(String(1000))
    isrc: Mapped[str | None] = mapped_column(String(32), index=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    metadata_source: Mapped[MetadataSource] = mapped_column(
        _enum(MetadataSource, "metadata_source")
    )
    spotify_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    tags_reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    album: Mapped[Album | None] = relationship(back_populates="tracks")
    artist_links: Mapped[list[TrackArtist]] = relationship(
        back_populates="track",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TrackArtist.position",
    )
    origins: Mapped[list[TrackOrigin]] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )
    rating: Mapped[TrackRating | None] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )
    rating_events: Mapped[list[RatingEvent]] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )
    tag_links: Mapped[list[TrackTag]] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def pseudonym(self) -> str:
        """Stable app-internal ID used in Gemini payloads; unrelated to Spotify IDs."""
        return f"T{self.id:04d}"


class TrackArtist(Base):
    __tablename__ = "track_artists"

    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    artist_id: Mapped[int] = mapped_column(
        ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)

    track: Mapped[Track] = relationship(back_populates="artist_links")
    artist: Mapped[Artist] = relationship(back_populates="track_links")

    __table_args__ = (CheckConstraint("position >= 0", name="position_non_negative"),)


class TrackOrigin(Base):
    """Where a track entered the library. Ranks and play times are deliberately not stored."""

    __tablename__ = "track_origins"

    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    origin: Mapped[TrackOriginKind] = mapped_column(
        _enum(TrackOriginKind, "track_origin_kind"), primary_key=True
    )
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    track: Mapped[Track] = relationship(back_populates="origins")

    __table_args__ = (_enum_check("origin", TrackOriginKind),)


# --- User input -----------------------------------------------------------


class TrackRating(Base):
    """Current rating; one row per track. History lives in RatingEvent."""

    __tablename__ = "track_ratings"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), unique=True)
    verdict: Mapped[Verdict] = mapped_column(_enum(Verdict, "verdict"), index=True)
    score: Mapped[int | None] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text)
    rated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, onupdate=utc_now)

    track: Mapped[Track] = relationship(back_populates="rating")

    __table_args__ = (
        _enum_check("verdict", Verdict),
        CheckConstraint("score IS NULL OR score BETWEEN 1 AND 5", name="score_range"),
    )


class RatingEvent(Base):
    """Append-only log of rating changes, used for taste-drift analysis."""

    __tablename__ = "rating_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    verdict: Mapped[Verdict] = mapped_column(_enum(Verdict, "verdict"))
    score: Mapped[int | None] = mapped_column(Integer)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    track: Mapped[Track] = relationship(back_populates="rating_events")

    __table_args__ = (
        _enum_check("verdict", Verdict),
        CheckConstraint("score IS NULL OR score BETWEEN 1 AND 5", name="score_range"),
        Index("ix_rating_events_track_id_occurred_at", "track_id", "occurred_at"),
    )


class Tag(Base):
    """A subjective, user-defined descriptor. Not an objective audio feature."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    track_links: Mapped[list[TrackTag]] = relationship(
        back_populates="tag", cascade="all, delete-orphan", passive_deletes=True
    )


class TrackTag(Base):
    __tablename__ = "track_tags"

    track_id: Mapped[int] = mapped_column(
        ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    track: Mapped[Track] = relationship(back_populates="tag_links")
    tag: Mapped[Tag] = relationship(back_populates="track_links")


class DailyTrack(Base):
    """One song on the record of a day. The record is chosen once and then stays as it is."""

    __tablename__ = "daily_tracks"

    # The calendar day in the app's time zone.
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"), index=True)
    # Why the song was chosen, in a few words (e.g. "#夜に聴く").
    label: Mapped[str] = mapped_column(String(300))
    # Set when the song is rated on the record. Songs liked earlier come back on it, so
    # having a rating does not tell whether it was answered today.
    answered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    __table_args__ = (
        UniqueConstraint("day", "track_id"),
        CheckConstraint("position >= 0", name="position_non_negative"),
    )


# --- Analysis and hypotheses ---------------------------------------------


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        _enum_check("kind", AnalysisKind),
        _enum_check("status", RunStatus),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[AnalysisKind] = mapped_column(_enum(AnalysisKind, "analysis_kind"))
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, "run_status"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, index=True)
    n_tracks: Mapped[int] = mapped_column(Integer, default=0)
    n_rated: Mapped[int] = mapped_column(Integer, default=0)
    stats_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # Exactly what was sent to the LLM, kept for auditing.
    llm_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    llm_model: Mapped[str | None] = mapped_column(String(200))
    llm_raw_response: Mapped[str | None] = mapped_column(Text)
    error_message: Mapped[str | None] = mapped_column(Text)

    hypotheses: Mapped[list[Hypothesis]] = relationship(back_populates="analysis_run")
    checks: Mapped[list[HypothesisCheck]] = relationship(
        back_populates="analysis_run", cascade="all, delete-orphan", passive_deletes=True
    )


class Hypothesis(Base):
    __tablename__ = "hypotheses"
    __table_args__ = (
        _enum_check("source", HypothesisSource),
        _enum_check("status", HypothesisStatus),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[HypothesisSource] = mapped_column(_enum(HypothesisSource, "hypothesis_source"))
    analysis_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="SET NULL"), index=True
    )
    # The refuted hypothesis that this one replaces.
    revised_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    # Machine-checkable rule; None when the AI produced something Python cannot evaluate.
    rule: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    uncertainty_note: Mapped[str | None] = mapped_column(Text)
    next_action: Mapped[str | None] = mapped_column(Text)
    status: Mapped[HypothesisStatus] = mapped_column(
        _enum(HypothesisStatus, "hypothesis_status"),
        default=HypothesisStatus.UNTESTED,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    analysis_run: Mapped[AnalysisRun | None] = relationship(back_populates="hypotheses")
    evidence: Mapped[list[HypothesisEvidence]] = relationship(
        back_populates="hypothesis", cascade="all, delete-orphan", passive_deletes=True
    )
    checks: Mapped[list[HypothesisCheck]] = relationship(
        back_populates="hypothesis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="HypothesisCheck.checked_at",
    )


class HypothesisEvidence(Base):
    __tablename__ = "hypothesis_evidence"
    __table_args__ = (
        _enum_check("stance", EvidenceStance),
        _enum_check("origin", EvidenceOrigin),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    hypothesis_id: Mapped[int] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="CASCADE"), index=True
    )
    stance: Mapped[EvidenceStance] = mapped_column(_enum(EvidenceStance, "evidence_stance"))
    origin: Mapped[EvidenceOrigin] = mapped_column(_enum(EvidenceOrigin, "evidence_origin"))
    statement: Mapped[str] = mapped_column(Text)
    metric: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    track_ids: Mapped[list[int] | None] = mapped_column(JSON)

    hypothesis: Mapped[Hypothesis] = relationship(back_populates="evidence")


class HypothesisCheck(Base):
    __tablename__ = "hypothesis_checks"
    __table_args__ = (_enum_check("verdict", CheckVerdict),)

    id: Mapped[int] = mapped_column(primary_key=True)
    hypothesis_id: Mapped[int] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="CASCADE"), index=True
    )
    analysis_run_id: Mapped[int] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True
    )
    result: Mapped[dict[str, Any]] = mapped_column(JSON)
    verdict: Mapped[CheckVerdict] = mapped_column(_enum(CheckVerdict, "check_verdict"))
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)

    hypothesis: Mapped[Hypothesis] = relationship(back_populates="checks")
    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="checks")


class Stratum(Base):
    """A stretch of months with a name for what the user liked then."""

    __tablename__ = "strata"

    id: Mapped[int] = mapped_column(primary_key=True)
    analysis_run_id: Mapped[int | None] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="SET NULL"), index=True
    )
    start_month: Mapped[str] = mapped_column(String(7))  # YYYY-MM, both inclusive
    end_month: Mapped[str] = mapped_column(String(7))
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    # Tags of songs that were liked in these months.
    tag_ids: Mapped[list[int]] = mapped_column(JSON)

    analysis_run: Mapped[AnalysisRun | None] = relationship()


# --- Infrastructure -------------------------------------------------------


class SpotifyCache(Base):
    """Cache for non-user-specific Spotify responses (search, single track)."""

    __tablename__ = "spotify_cache"

    key: Mapped[str] = mapped_column(String(500), primary_key=True)
    response: Mapped[dict[str, Any]] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class OAuthPending(Base):
    """PKCE verifier keyed by `state`; the callback may reach another server instance."""

    __tablename__ = "oauth_pending"

    state: Mapped[str] = mapped_column(String(128), primary_key=True)
    code_verifier: Mapped[str] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class SpotifyToken(Base):
    """The single Spotify OAuth token, encrypted with the app's secret key."""

    __tablename__ = "spotify_tokens"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    ciphertext: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)


class LoginSession(Base):
    """A signed-in browser. Only the SHA-256 of the cookie value is stored."""

    __tablename__ = "login_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True)


class LoginFailure(Base):
    """Failed sign-in attempts, kept briefly to slow down password guessing."""

    __tablename__ = "login_failures"

    id: Mapped[int] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utc_now, index=True)
