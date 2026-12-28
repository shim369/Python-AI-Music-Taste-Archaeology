import { describe, expect, it } from "vitest";

import type { TasteReport } from "./api";
import { buildTracks, monthLabel, pct, playhead, points, progressForTrack } from "./tracklist";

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

describe("formatting", () => {
  it("formats rates and differences", () => {
    expect(pct(0.536)).toBe("54%");
    expect(pct(null)).toBe("—");
    expect(points(0.14)).toBe("+14pt");
    expect(points(-0.05)).toBe("−5pt");
    expect(points(0)).toBe("±0pt");
    expect(monthLabel("2026-03")).toBe("2026年3月");
  });
});

describe("buildTracks", () => {
  it("returns nothing for an empty library", () => {
    expect(buildTracks(report({ data_quality: { n_tracks: 0, n_rated: 0, n_unrated: 0 }, distribution: { like_rate: rate(0, 0) } }))).toEqual([]);
  });

  it("numbers SIDE A and SIDE B separately", () => {
    const tracks = buildTracks(
      report({
        tags: [
          { tag_id: 1, tag_name: "夜に聴く", with_tag: rate(17, 25), without_tag: rate(16, 30), like_rate_comparison: { n_a: 25, n_b: 30, diff: 0.14, ci_low: 0.03, ci_high: 0.25, finding: "higher" } },
          { tag_id: 2, tag_name: "明るい", with_tag: rate(9, 10), without_tag: rate(20, 46), like_rate_comparison: { n_a: 10, n_b: 46, diff: 0.4, ci_low: -0.1, ci_high: 0.6, finding: "unclear" } },
        ],
        monthly: [
          { month: "2026-11", n_like: 3, n_neutral: 0, n_dislike: 0, like_rate: rate(3, 3), mean_score: { n: 0, mean: null }, track_ids: [] },
          { month: "2026-12", n_like: 18, n_neutral: 5, n_dislike: 5, like_rate: rate(18, 28), mean_score: { n: 0, mean: null }, track_ids: [] },
        ],
        drift: { window_size: 10, first_vs_last: { n_a: 6, n_b: 10, diff: 0.08, ci_low: -0.2, ci_high: 0.3, finding: "unclear" } },
        artists: [{ key: "1", label: "歌手A", n_rated: 6, like_rate: rate(5, 6), sufficient: true }],
      }),
    );

    expect(tracks.map((t) => [t.no, t.title, t.value])).toEqual([
      ["A1", "好き率", "54%"],
      ["A2", "#夜に聴く", "+14pt"], // the unclear tag is left out
      ["A3", "2026年12月の好き率", "64%"], // November has too few ratings
      ["A4", "評価待ち", "64曲"],
      ["B1", "最初と最近の好き率", "+8pt"],
      ["B2", "歌手A", "83%"],
    ]);
    expect(tracks[1].detail).toEqual(["好き率 68%（それ以外 53%）", "n=25・95%区間 +3pt〜+25pt"]);
    expect(tracks[4].detail[1]).toBe("はっきりした差はまだない");
    expect(tracks[5].fromSpotify).toBe(true);
  });
});

describe("playhead", () => {
  it("drops the needle first, then walks through the tracks", () => {
    expect(playhead(0, 4)).toEqual({ dropped: 0, play: 0, index: -1 });
    expect(playhead(0.12, 4).index).toBe(-1);
    expect(playhead(0.13, 4).index).toBe(0);
    expect(playhead(0.99, 4).index).toBe(3);
    expect(playhead(1, 4).index).toBe(3);
    expect(playhead(0.5, 0).index).toBe(-1);
  });

  it("jumps to the middle of a track", () => {
    for (let i = 0; i < 5; i++) expect(playhead(progressForTrack(i, 5), 5).index).toBe(i);
  });
});
