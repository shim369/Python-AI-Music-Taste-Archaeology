// Texts and numbers for the hypotheses page. The verdicts come from the API, which
// calculates them; nothing here interprets what Gemini wrote.

import type { CheckVerdict, Hypothesis } from "./api";
import { pct } from "./tracklist";

export const CHECK_LABELS: Record<CheckVerdict, string> = {
  supported: "当たり",
  not_supported: "はずれ",
  inconclusive: "まだ不明",
  not_evaluable: "判定できない",
};

export function metricValue(h: Pick<Hypothesis, "metric">, value: number | null): string {
  if (value === null) return "—";
  return h.metric === "like_rate" ? pct(value) : `${value.toFixed(1)}点`;
}

// Bar length in percent: rates run from 0 to 1, scores from 1 to 5.
export function barWidth(h: Pick<Hypothesis, "metric">, value: number | null): number {
  if (value === null) return 0;
  return Math.round((h.metric === "like_rate" ? value : (value - 1) / 4) * 100);
}

// How many more ratings each group needs before the hypothesis can be judged.
export function missingRatings(h: Hypothesis): string | null {
  const c = h.judgement.comparison;
  if (!c || c.finding !== "insufficient_data") return null;
  const parts = [
    c.needed_a ? `タグあり あと${c.needed_a}曲` : null,
    c.needed_b ? `それ以外 あと${c.needed_b}曲` : null,
  ].filter(Boolean);
  return parts.length ? parts.join("・") : null;
}

export interface GenreSeed {
  genre: string;
  hypothesis: string;
}

// Genres to look for new music with: only from hypotheses that point to liking something
// and that the ratings have not refuted. Those that hold come first.
export function genreSeeds(hypotheses: Hypothesis[]): GenreSeed[] {
  const usable = hypotheses.filter(
    (h) => h.direction === "higher" && (h.judgement.verdict === "supported" || h.judgement.verdict === "inconclusive"),
  );
  usable.sort((a, b) => Number(b.judgement.verdict === "supported") - Number(a.judgement.verdict === "supported"));
  const seen = new Set<string>();
  return usable.flatMap((h) =>
    h.genres.flatMap((genre) => {
      if (seen.has(genre)) return [];
      seen.add(genre);
      return [{ genre, hypothesis: h.title }];
    }),
  );
}

export function genreQuery(genre: string): string {
  return `genre:"${genre.replaceAll('"', "")}"`;
}
