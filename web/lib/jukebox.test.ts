import { describe, expect, it } from "vitest";

import { labelColor } from "./labels";
import { approach, CARRY_AT, HIGH, LIFT_AT, NEEDLE_AT, PLATTER, type Pose, rackPose, rackWindow, rackX, targetFor, WINDOW } from "./jukebox";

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

// Lets a record follow its targets for a while, at 60 frames a second.
function follow(from: Pose, slot: number, slots: number, chosen: boolean, seconds: number, seen: (pose: Pose, at: number) => void = () => {}): Pose {
  const pose = { ...from };
  for (let at = 0; at < seconds; at += 1 / 60) {
    const target = targetFor(pose, slot, slots, chosen, at);
    for (const key of ["x", "y", "z", "face"] as const) pose[key] = approach(pose[key], target[key], 1 / 60);
    seen({ ...pose }, at);
  }
  return pose;
}

describe("rackX", () => {
  it("keeps the rack beside the player however many months there are", () => {
    for (const slots of [4, 6, 12]) expect(rackX(slots - 1, slots)).toBeCloseTo(rackX(3, 4));
    expect(rackX(0, 1)).toBe(rackX(0, 4)); // a single month stands at the start of the rack
    expect(rackX(11, 12) + 1.35).toBeLessThan(PLATTER.x - 1.35);
  });
});

describe("targetFor", () => {
  it.each([1, 6, 12])("lifts the chosen of %i records, carries it over and lays it on the player before the needle", (slots) => {
    const slot = slots - 1;
    let top = 0;
    const end = follow(rackPose(slot, slots), slot, slots, true, NEEDLE_AT, (pose, at) => {
      top = Math.max(top, pose.y);
      if (at < LIFT_AT) expect(pose.y).toBeCloseTo(1.65);
      if (pose.y < 2.9 && at < CARRY_AT) expect(pose.face).toBeLessThan(0.05); // still between its neighbours
    });
    expect(top).toBeGreaterThan(HIGH - 0.1);
    for (const key of ["x", "y", "z"] as const) expect(Math.abs(end[key] - PLATTER[key])).toBeLessThan(0.05);
    expect(end.face).toBeGreaterThan(1.98);
  });

  it("brings the record before back to its own place", () => {
    const end = follow({ ...PLATTER, face: 2 }, 1, 6, false, 4, (pose, at) => {
      if (at < LIFT_AT) expect(pose.face).toBe(2); // waits for the needle to leave
    });
    const home = rackPose(1, 6);
    for (const key of ["x", "y", "z", "face"] as const) expect(Math.abs(end[key] - home[key])).toBeLessThan(0.05);
  });

  it("plays the same month again from the start, also when it is the only one", () => {
    let high = 0;
    const end = follow({ ...PLATTER, face: 2 }, 0, 1, true, NEEDLE_AT, (pose) => void (high = Math.max(high, pose.y)));
    expect(high).toBeGreaterThan(HIGH - 0.2);
    expect(end.face).toBeGreaterThan(1.98);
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
  it("is red for every month with songs, grey without", () => {
    expect(labelColor(1)).toBe(labelColor(30));
    expect(labelColor(0)).not.toBe(labelColor(1));
  });
});
