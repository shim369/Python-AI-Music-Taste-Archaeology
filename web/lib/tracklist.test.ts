import { describe, expect, it } from "vitest";

import type { TasteReport } from "./api";
import { buildThemes, monthLabel } from "./tracklist";

const rate = (k: number, n: number) => ({ n, k, rate: n ? k / n : null, ci_low: n ? 0.4 : null, ci_high: n ? 0.68 : null });

function report(overrides: Partial<TasteReport> = {}): TasteReport {
  return {
    generated_at: "2026-12-28T00:00:00Z",
    thresholds: { min_group_size: 5, confidence_level: 0.95, drift_window_size: 10 },
    data_quality: { n_tracks: 120, n_rated: 56, n_unrated: 64 },
    distribution: { like_rate: rate(30, 56) },
    artists: [],
    tags: [],
    drift: { window_size: 10, first_vs_last: null },
    monthly: [],
    ...overrides,
  };
}

describe("buildThemes", () => {
  it("starts with liked songs when nothing else is known", () => {
    expect(buildThemes(report({ data_quality: { n_tracks: 0, n_rated: 0, n_unrated: 0 } }))).toEqual([{ side: "A", label: "好きな曲", source: { from: "liked" } }]);
    expect(monthLabel("2026-03")).toBe("2026年3月");
  });

  it("names each theme without any figure", () => {
    const themes = buildThemes(
      report({
        tags: [
          { tag_id: 1, tag_name: "夜に聴く", with_tag: rate(17, 25), without_tag: rate(16, 30), like_rate_comparison: { n_a: 25, n_b: 30, diff: 0.14, ci_low: 0.03, ci_high: 0.25, finding: "higher" } },
          { tag_id: 2, tag_name: "明るい", with_tag: rate(9, 10), without_tag: rate(20, 46), like_rate_comparison: { n_a: 10, n_b: 46, diff: 0.4, ci_low: -0.1, ci_high: 0.6, finding: "unclear" } },
        ],
        monthly: [
          { month: "2026-11", n_like: 3, n_neutral: 0, n_dislike: 0, like_rate: rate(3, 3), mean_score: { n: 0, mean: null }, track_ids: [1, 2, 3] },
          { month: "2026-12", n_like: 18, n_neutral: 5, n_dislike: 5, like_rate: rate(18, 28), mean_score: { n: 0, mean: null }, track_ids: [4, 5] },
        ],
        drift: { window_size: 10, first_vs_last: { n_a: 6, n_b: 10, diff: 0.08, ci_low: -0.2, ci_high: 0.3, finding: "unclear" } },
        artists: [{ key: "1", label: "歌手A", n_rated: 6, like_rate: rate(5, 6), sufficient: true }],
      }),
    );

    expect(themes).toEqual([
      { side: "A", label: "好きな曲", source: { from: "liked" } },
      { side: "A", label: "#夜に聴く", source: { from: "tag", name: "夜に聴く" } }, // the unclear tag is left out
      { side: "A", label: "2026年12月", source: { from: "ids", ids: [4, 5] } }, // November has too few ratings
      { side: "A", label: "評価待ち", source: { from: "unrated" } },
      { side: "B", label: "最近の好き", source: { from: "recent" } },
      { side: "B", label: "好きなアーティスト", source: { from: "artist", name: "歌手A" } },
    ]);
  });
});
