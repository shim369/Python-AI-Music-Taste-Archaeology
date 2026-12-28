import { describe, expect, it } from "vitest";

import { labelColor } from "./labels";
import { approach, poseFor, rackWindow, WINDOW } from "./jukebox";

describe("rackWindow", () => {
  it("shows every month when they fit", () => {
    expect(rackWindow(5, 4)).toEqual({ start: 0, end: 5 });
  });

  it("slides to keep the selected month in view", () => {
    expect(rackWindow(30, 0)).toEqual({ start: 0, end: WINDOW });
    expect(rackWindow(30, 29)).toEqual({ start: 30 - WINDOW, end: 30 });
    const w = rackWindow(30, 15);
    expect(15).toBeGreaterThanOrEqual(w.start);
    expect(15).toBeLessThan(w.end);
  });
});

describe("poseFor", () => {
  it("lifts the chosen record, then lays it on the player", () => {
    expect(poseFor(2, 5, false, "lifted").face).toBe(0);
    expect(poseFor(2, 5, true, "lifted")).toMatchObject({ y: 4, face: 1 });
    expect(poseFor(2, 5, true, "playing")).toMatchObject({ face: 2 });
  });
});

describe("approach", () => {
  it("moves towards the target without overshooting", () => {
    const v = approach(0, 1, 0.1);
    expect(v).toBeGreaterThan(0);
    expect(v).toBeLessThan(1);
    expect(approach(0, 1, 10)).toBeCloseTo(1, 5);
  });
});

describe("labelColor", () => {
  it("runs from pale pink to red, grey without data", () => {
    expect(labelColor(0.4, 0.4, 0.7)).toBe("#f0c9c2");
    expect(labelColor(0.7, 0.4, 0.7)).toBe("#d23a2c");
    expect(labelColor(null, 0.4, 0.7)).toBe("#c9c2b6");
  });
});
