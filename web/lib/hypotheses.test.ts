import { describe, expect, it } from "vitest";

import type { CheckVerdict, Hypothesis } from "./api";
import { genreQuery, genreSeeds, missingRatings, scoreText, scoreWidth } from "./hypotheses";

function hypothesis(title: string, verdict: CheckVerdict, genres: string[], changes: Partial<Hypothesis> = {}): Hypothesis {
  return {
    id: 1,
    title,
    description: "",
    uncertainty: null,
    created_at: "",
    tags: ["哀愁"],
    metric: "like_rate",
    direction: "higher",
    genres,
    judgement: { verdict, comparison: null, value_with: null, value_without: null },
    ...changes,
  };
}

describe("genreSeeds", () => {
  it("puts hypotheses that hold first and drops refuted and downward ones", () => {
    const seeds = genreSeeds([
      hypothesis("open", "inconclusive", ["ambient", "shoegaze"]),
      hypothesis("wrong", "not_supported", ["metal"]),
      hypothesis("down", "supported", ["edm"], { direction: "lower" }),
      hypothesis("holds", "supported", ["shoegaze"]),
    ]);
    expect(seeds).toEqual([
      { genre: "shoegaze", hypothesis: "holds" },
      { genre: "ambient", hypothesis: "open" },
    ]);
  });

  it("keeps a genre inside the quoted search filter", () => {
    expect(genreQuery('r&b" artist:"x')).toBe('genre:"r&b artist:x"');
  });
});

describe("values", () => {
  it("shows mean scores on the 1 to 5 scale", () => {
    expect(scoreText(4)).toBe("4.0点");
    expect(scoreText(null)).toBe("—");
    expect(scoreWidth(5)).toBe(100);
    expect(scoreWidth(1)).toBe(0);
  });

  it("says how many ratings are missing", () => {
    const comparison = { n_a: 3, n_b: 9, diff: 0.2, ci_low: 0, ci_high: 0.5, finding: "insufficient_data" as const, needed_a: 2, needed_b: 0 };
    const h = hypothesis("x", "inconclusive", [], { judgement: { verdict: "inconclusive", comparison, value_with: 1, value_without: 0.8 } });
    expect(missingRatings(h)).toBe("タグあり あと2曲");
    expect(missingRatings(hypothesis("y", "supported", []))).toBeNull();
  });
});
