// Turns the taste report into the record's track list: SIDE A is the current picture,
// SIDE B is how it has changed. Only results with enough data become tracks, and every
// value keeps its sample size, so the turntable never overstates a finding.

import type { Comparison, RateEstimate, TasteReport } from "./api";
import type { SongSource } from "./songs";

export type Side = "A" | "B";

export interface Track {
  no: string; // "A1", "B2", ...
  side: Side;
  title: string;
  value: string;
  detail: string[];
  // True when the result comes from Spotify metadata (an artist name), so the page shows
  // the Spotify attribution.
  fromSpotify?: boolean;
  // The song that sounds when the needle is on this track; any liked song when unset.
  song?: SongSource;
}

export function pct(rate: number | null): string {
  return rate === null ? "—" : `${Math.round(rate * 100)}%`;
}

export function points(diff: number | null): string {
  if (diff === null) return "—";
  const p = Math.round(diff * 100);
  return `${p > 0 ? "+" : p < 0 ? "−" : "±"}${Math.abs(p)}pt`;
}

function interval(e: Pick<RateEstimate, "ci_low" | "ci_high">, level: number): string | null {
  if (e.ci_low === null || e.ci_high === null) return null;
  return `${Math.round(level * 100)}%区間 ${pct(e.ci_low)}〜${pct(e.ci_high)}`;
}

function diffInterval(c: Comparison, level: number): string | null {
  if (c.ci_low === null || c.ci_high === null) return null;
  return `${Math.round(level * 100)}%区間 ${points(c.ci_low)}〜${points(c.ci_high)}`;
}

export function monthLabel(month: string): string {
  const [year, m] = month.split("-");
  return `${year}年${Number(m)}月`;
}

export function buildTracks(report: TasteReport): Track[] {
  const t = report.thresholds;
  const level = t.confidence_level;
  const a: Omit<Track, "no" | "side">[] = [];
  const b: Omit<Track, "no" | "side">[] = [];

  const like = report.distribution.like_rate;
  if (like.n > 0) {
    a.push({
      title: "好き率",
      value: pct(like.rate),
      detail: [`評価した${like.n}曲のうち${like.k}曲が「好き」`, interval(like, level)].filter(isText),
    });
  }

  // The tag with the clearest positive tendency (interval above zero), else none.
  const tag = report.tags
    .filter((r) => r.like_rate_comparison.finding === "higher" && r.like_rate_comparison.diff !== null)
    .sort((x, y) => (y.like_rate_comparison.diff ?? 0) - (x.like_rate_comparison.diff ?? 0))[0];
  if (tag) {
    const c = tag.like_rate_comparison;
    a.push({
      title: `#${tag.tag_name}`,
      value: points(c.diff),
      detail: [
        `好き率 ${pct(tag.with_tag.rate)}（それ以外 ${pct(tag.without_tag.rate)}）`,
        [`n=${c.n_a}`, diffInterval(c, level)].filter(isText).join("・"),
      ],
      song: { from: "tag", name: tag.tag_name },
    });
  }

  const best = report.monthly
    .filter((m) => m.like_rate.n >= t.min_group_size && m.like_rate.rate !== null)
    .sort((x, y) => (y.like_rate.rate ?? 0) - (x.like_rate.rate ?? 0) || y.month.localeCompare(x.month))[0];
  if (best) {
    a.push({
      title: `${monthLabel(best.month)}の好き率`,
      value: pct(best.like_rate.rate),
      detail: [`${pct(best.like_rate.rate)}（n=${best.like_rate.n}）`, "いちばん高い月"],
      song: { from: "ids", ids: best.track_ids },
    });
  }

  if (report.data_quality.n_unrated > 0) {
    a.push({
      title: "評価待ち",
      value: `${report.data_quality.n_unrated}曲`,
      detail: ["まだ評価していない曲", "評価すると分析が増えます"],
      song: { from: "unrated" },
    });
  }

  const drift = report.drift.first_vs_last;
  if (drift && drift.diff !== null && drift.finding !== "insufficient_data") {
    b.push({
      title: "最初と最近の好き率",
      value: points(drift.diff),
      detail: [
        `最初の${report.drift.window_size}曲と最近の${drift.n_a}曲の差`,
        drift.finding === "higher" ? "最近のほうが好き" : drift.finding === "lower" ? "最近のほうが辛口" : "はっきりした差はまだない",
      ],
    });
  }

  const artist = report.artists
    .filter((g) => g.sufficient && g.like_rate.rate !== null)
    .sort((x, y) => (y.like_rate.rate ?? 0) - (x.like_rate.rate ?? 0) || y.n_rated - x.n_rated)[0];
  if (artist) {
    b.push({
      title: artist.label,
      value: pct(artist.like_rate.rate),
      detail: [`評価した${artist.n_rated}曲の好き率`, "いちばん好き率の高いアーティスト"],
      fromSpotify: true,
      song: { from: "artist", name: artist.label },
    });
  }

  return [
    ...a.map((x, i) => ({ ...x, no: `A${i + 1}`, side: "A" as const })),
    ...b.map((x, i) => ({ ...x, no: `B${i + 1}`, side: "B" as const })),
  ];
}

function isText(v: string | null): v is string {
  return v !== null && v !== "";
}
