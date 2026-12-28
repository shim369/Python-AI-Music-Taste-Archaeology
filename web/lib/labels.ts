import type { Comparison, Finding, Origin, RateEstimate, Verdict } from "./api";
import { pct, points } from "./tracklist";

export const VERDICTS: Verdict[] = ["like", "neutral", "dislike", "unrated"];

export const VERDICT_LABELS: Record<Verdict, string> = {
  like: "好き",
  neutral: "普通",
  dislike: "好きではない",
  unrated: "未評価",
};

export const ORIGIN_LABELS: Record<Origin, string> = {
  manual: "手動登録",
  search: "Spotify検索",
  saved: "保存済み",
  top_short: "トップ曲(4週間)",
  top_medium: "トップ曲(6か月)",
  top_long: "トップ曲(1年)",
  recent: "最近再生",
};

export const LIBRARY_SOURCES: { origin: Origin; label: string }[] = [
  { origin: "saved", label: "保存済みの曲（いいねした曲）" },
  { origin: "top_short", label: "よく聴く曲（直近4週間・最大50曲）" },
  { origin: "top_medium", label: "よく聴く曲（直近6か月・最大50曲）" },
  { origin: "top_long", label: "よく聴く曲（直近1年・最大50曲）" },
  { origin: "recent", label: "最近再生した曲（最大50曲）" },
];

export const FINDING_LABELS: Record<Finding, string> = {
  insufficient_data: "データ不足",
  higher: "高い傾向",
  lower: "低い傾向",
  no_practical_difference: "ほぼ差なし",
  unclear: "はっきりしない",
};

// Policy: say that the metadata comes from Spotify and link back to it.
export const SPOTIFY_ATTRIBUTION = "楽曲情報・ジャケット画像の提供元: Spotify";

export function fmtRate(e: RateEstimate, level: number): string {
  if (e.rate === null) return "—（n=0）";
  return `${pct(e.rate)}（${e.k}/${e.n}、${Math.round(level * 100)}%区間 ${pct(e.ci_low)}〜${pct(e.ci_high)}）`;
}

export function fmtDiff(c: Comparison): string {
  if (c.diff === null || c.ci_low === null || c.ci_high === null) return "—";
  return `${points(c.diff)}（${points(c.ci_low)}〜${points(c.ci_high)}）`;
}

export function fmtFinding(c: Comparison): string {
  const label = FINDING_LABELS[c.finding];
  if (c.finding === "insufficient_data" && c.needed_a !== undefined && c.needed_b !== undefined) {
    return `${label}（あと ${c.needed_a} / ${c.needed_b} 件）`;
  }
  return label;
}

// Label colour of a month's record: pale pink at the lowest like rate, full red at the
// highest; months without ratings stay grey.
export function labelColor(rate: number | null, min: number, max: number): string {
  if (rate === null) return "#c9c2b6";
  const t = max > min ? (rate - min) / (max - min) : 1;
  const from = [0xf0, 0xc9, 0xc2];
  const to = [0xd2, 0x3a, 0x2c];
  const mix = from.map((f, i) => Math.round(f + (to[i] - f) * t));
  return `#${mix.map((v) => v.toString(16).padStart(2, "0")).join("")}`;
}
