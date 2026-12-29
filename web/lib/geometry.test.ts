import { describe, expect, it } from "vitest";

import { armYaw, bandAt, DISC_CENTER, GROOVE_INNER, GROOVE_OUTER, grooveRadius, REST_RADIUS, stylus } from "./geometry";

describe("armYaw", () => {
  it.each([GROOVE_OUTER, 1.8, GROOVE_INNER, REST_RADIUS])("puts the stylus %f from the centre", (radius) => {
    const tip = stylus(armYaw(radius));
    expect(Math.hypot(tip.x - DISC_CENTER.x, tip.z - DISC_CENTER.z)).toBeCloseTo(radius, 6);
    expect(tip.z).toBeGreaterThan(-0.5); // on the viewer's side, not behind the platter
  });

  it("moves the stylus inwards as the record plays", () => {
    const outer = stylus(armYaw(GROOVE_OUTER));
    const inner = stylus(armYaw(GROOVE_INNER));
    expect(Math.hypot(inner.x - DISC_CENTER.x, inner.z)).toBeLessThan(Math.hypot(outer.x - DISC_CENTER.x, outer.z));
  });
});

describe("bandAt", () => {
  it("finds the track under a click", () => {
    for (let i = 0; i < 4; i++) expect(bandAt(grooveRadius((i + 0.5) / 4), 4)).toBe(i);
    expect(bandAt(2.69, 4)).toBe(0); // the rim
    expect(bandAt(0.2, 4)).toBe(3); // the label
  });
});
