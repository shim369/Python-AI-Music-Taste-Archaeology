import { describe, expect, it } from "vitest";

import { deckAt, grooveOf } from "./deck";

describe("deckAt", () => {
  it("goes from the arm on its rest to the needle on the record", () => {
    expect(deckAt(0, 0.2)).toEqual({ tilt: 0, over: 0, lift: 1, groove: 0.2 });
    expect(deckAt(1, 0.2)).toEqual({ tilt: 1, over: 1, lift: 0, groove: 0.2 });
  });

  it("lowers the needle only once the arm is over the record", () => {
    for (let t = 0; t <= 1; t += 0.01) {
      const { over, lift } = deckAt(t, 0);
      if (over < 1) expect(lift).toBe(1);
    }
  });
});

describe("grooveOf", () => {
  it("keeps the needle within the track while its song plays, and moves inward", () => {
    for (let i = 0; i < 6; i++) {
      for (const song of [0, 0.5, 1]) expect(Math.floor(grooveOf(i, 6, song) * 6)).toBe(i);
      expect(grooveOf(i, 6, 1)).toBeGreaterThan(grooveOf(i, 6, 0));
    }
  });
});
