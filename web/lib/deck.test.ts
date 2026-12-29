import { describe, expect, it } from "vitest";

import { deckAt, deckLength, progressForTrack } from "./deck";

const sides = { a: 4, b: 2 };
const at = (units: number) => deckAt(units / deckLength(sides), sides);

describe("deckAt", () => {
  it("starts with the arm on its rest and the needle up", () => {
    expect(deckAt(0, sides)).toEqual({ tilt: 0, over: 0, lift: 1, groove: 0, flip: 0, side: "A", index: -1 });
  });

  it("only counts a track as under the needle once the needle touches the record", () => {
    for (let u = 0; u < 1; u += 0.05) expect(at(u).index).toBe(-1);
    expect(at(1.01)).toMatchObject({ lift: 0, over: 1, index: 0, side: "A" });
  });

  it("walks inward through SIDE A, turns the record with the needle up, then plays SIDE B", () => {
    expect([1.5, 2.5, 3.5, 4.5].map((u) => at(u).index)).toEqual([0, 1, 2, 3]);
    expect(at(4.9).groove).toBeGreaterThan(at(1.5).groove);

    const middle = at(5.5);
    expect(middle.index).toBe(-1);
    expect(middle.lift).toBe(1);
    expect(middle.flip).toBeCloseTo(0.5);

    expect(at(6.01)).toMatchObject({ lift: 0, flip: 1, side: "B", index: 4 });
    expect(at(6.01).groove).toBeLessThan(0.05);
    expect(deckAt(1, sides)).toMatchObject({ index: 5, groove: 1 });
  });

  it("moves without jumps", () => {
    let last = deckAt(0, sides);
    for (let p = 0.0005; p <= 1; p += 0.0005) {
      const next = deckAt(p, sides);
      for (const key of ["tilt", "over", "lift", "flip"] as const) expect(Math.abs(next[key] - last[key])).toBeLessThan(0.08);
      // The groove may only jump back to the rim while the needle is up.
      if (Math.abs(next.groove - last.groove) > 0.05) expect(last.lift).toBe(1);
      last = next;
    }
  });

  it("jumps into every track", () => {
    for (const s of [sides, { a: 3, b: 0 }, { a: 0, b: 2 }, { a: 1, b: 1 }]) {
      for (let i = 0; i < s.a + s.b; i++) expect(deckAt(progressForTrack(i, s), s).index).toBe(i);
    }
  });

  it("copes with a record that has one side or none", () => {
    expect(deckAt(1, { a: 3, b: 0 })).toMatchObject({ index: 2, flip: 0, side: "A" });
    expect(deckAt(0, { a: 0, b: 2 })).toMatchObject({ index: -1, flip: 1, side: "B" });
    expect(deckAt(0.5, { a: 0, b: 0 }).index).toBe(-1);
  });
});
