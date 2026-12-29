// Turns the taste report into the themes of the record: SIDE A is the current picture,
// SIDE B is how it has changed. A theme only says which songs it takes; `pressRecord` in
// songs.ts puts a real song on each one. Themes without enough data are left out.

import type { TasteReport } from "./api";

export type Side = "A" | "B";

// Where a theme takes its songs from. All but `unrated` choose among the songs rated 好き.
export type SongSource =
  | { from: "liked" }
  | { from: "recent" }
  | { from: "unrated" }
  | { from: "tag"; name: string }
  | { from: "artist"; name: string }
  | { from: "ids"; ids: number[] };

export interface Theme {
  side: Side;
  label: string; // why the song is on the record, in a few words
  source: SongSource;
}

export function monthLabel(month: string): string {
  const [year, m] = month.split("-");
  return `${year}年${Number(m)}月`;
}

export function buildThemes(report: TasteReport): Theme[] {
  const themes: Theme[] = [{ side: "A", label: "好きな曲", source: { from: "liked" } }];

  // The tag with the clearest positive tendency (interval above zero), else none.
  const tag = report.tags
    .filter((r) => r.like_rate_comparison.finding === "higher" && r.like_rate_comparison.diff !== null)
    .sort((x, y) => (y.like_rate_comparison.diff ?? 0) - (x.like_rate_comparison.diff ?? 0))[0];
  if (tag) themes.push({ side: "A", label: `#${tag.tag_name}`, source: { from: "tag", name: tag.tag_name } });

  const month = report.monthly
    .filter((m) => m.like_rate.n >= report.thresholds.min_group_size && m.like_rate.rate !== null)
    .sort((x, y) => (y.like_rate.rate ?? 0) - (x.like_rate.rate ?? 0) || y.month.localeCompare(x.month))[0];
  if (month) themes.push({ side: "A", label: monthLabel(month.month), source: { from: "ids", ids: month.track_ids } });

  if (report.data_quality.n_unrated > 0) themes.push({ side: "A", label: "評価待ち", source: { from: "unrated" } });

  // Set once there are enough ratings to tell the first ones from the latest ones.
  if (report.drift.first_vs_last) themes.push({ side: "B", label: "最近の好き", source: { from: "recent" } });

  const artist = report.artists
    .filter((g) => g.sufficient && g.like_rate.rate !== null)
    .sort((x, y) => (y.like_rate.rate ?? 0) - (x.like_rate.rate ?? 0) || y.n_rated - x.n_rated)[0];
  if (artist) themes.push({ side: "B", label: "好きなアーティスト", source: { from: "artist", name: artist.label } });

  return themes;
}
