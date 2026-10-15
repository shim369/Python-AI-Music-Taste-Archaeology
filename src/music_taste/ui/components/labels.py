"""Japanese labels and number formatting shared by the pages."""

from __future__ import annotations

from music_taste.config import AnalysisThresholds
from music_taste.database.models import TrackOriginKind, Verdict
from music_taste.services.analysis.report import Comparison, MeanEstimate, RateEstimate
from music_taste.services.analysis.stats import Finding

VERDICT_LABELS: dict[Verdict, str] = {
    Verdict.LIKE: "好き",
    Verdict.NEUTRAL: "普通",
    Verdict.DISLIKE: "好きではない",
    Verdict.UNRATED: "未評価",
}

# Policy II.4.1 / II.4.2: say that the metadata comes from Spotify and link back to it.
SPOTIFY_ATTRIBUTION = "楽曲情報・ジャケット画像の提供元: Spotify"

ORIGIN_LABELS: dict[TrackOriginKind, str] = {
    TrackOriginKind.MANUAL: "手動登録",
    TrackOriginKind.SEARCH: "Spotify検索",
    TrackOriginKind.SAVED: "保存済み",
    TrackOriginKind.TOP_SHORT: "トップ曲(4週間)",
    TrackOriginKind.TOP_MEDIUM: "トップ曲(6か月)",
    TrackOriginKind.TOP_LONG: "トップ曲(1年)",
    TrackOriginKind.RECENT: "最近再生",
}

FINDING_LABELS: dict[Finding, str] = {
    Finding.INSUFFICIENT_DATA: "データ不足",
    Finding.HIGHER: "高い傾向",
    Finding.LOWER: "低い傾向",
    Finding.NO_PRACTICAL_DIFFERENCE: "ほぼ差なし",
    Finding.UNCLEAR: "はっきりしない",
}


def pct(value: float | None) -> str:
    return "-" if value is None else f"{value * 100:.0f}%"


def fmt_rate(estimate: RateEstimate, thresholds: AnalysisThresholds) -> str:
    if estimate.rate is None:
        return "-（n=0）"
    level = f"{thresholds.confidence_level * 100:.0f}%"
    return (
        f"{pct(estimate.rate)}（{estimate.k}/{estimate.n}、"
        f"{level}区間 {pct(estimate.ci_low)}〜{pct(estimate.ci_high)}）"
    )


def fmt_mean(estimate: MeanEstimate) -> str:
    return "-（n=0）" if estimate.mean is None else f"{estimate.mean:.2f}（n={estimate.n}）"


def fmt_diff_points(comparison: Comparison) -> str:
    """Difference of two rates in percentage points."""
    if comparison.diff is None or comparison.ci_low is None or comparison.ci_high is None:
        return "-"
    return (
        f"{comparison.diff * 100:+.0f}pt"
        f"（{comparison.ci_low * 100:+.0f}〜{comparison.ci_high * 100:+.0f}）"
    )


def fmt_diff_score(comparison: Comparison) -> str:
    if comparison.diff is None or comparison.ci_low is None or comparison.ci_high is None:
        return "-"
    return f"{comparison.diff:+.2f}（{comparison.ci_low:+.2f}〜{comparison.ci_high:+.2f}）"


def fmt_finding(comparison: Comparison) -> str:
    label = FINDING_LABELS[comparison.finding]
    if comparison.finding is Finding.INSUFFICIENT_DATA:
        return f"{label}（あと {comparison.needed_a} / {comparison.needed_b} 件）"
    return label
