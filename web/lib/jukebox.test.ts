import { describe, expect, it } from "vitest";

import { CARDS, isLong, monthInYear, pageCount, poseAt, rackFor, RADIUS, recordsOf, travel, travelTime, yearsOf } from "./jukebox";

const m = (month: string, songs: number) => ({ month, track_ids: Array.from({ length: songs }, (_, i) => i) });
const months = [m("2025-03", 2), m("2025-04", 0), m("2025-11", 5), m("2026-01", 0), m("2026-03", 1), m("2026-12", 9), m("2027-01", 0)];

describe("years and records", () => {
  it("only counts months with songs", () => {
    expect(yearsOf(months)).toEqual(["2025", "2026"]);
    expect(recordsOf(months, "2025").map((x) => x.month)).toEqual(["2025-03", "2025-11"]);
  });

  it("keeps the month in another year, or takes its last record", () => {
    expect(monthInYear(months, "2025", "2026-03")).toBe("2025-03");
    expect(monthInYear(months, "2025", "2026-12")).toBe("2025-11");
    expect(monthInYear(months, "2027", "2026-12")).toBeNull();
  });
});

describe("cards", () => {
  it("fills whole pages", () => {
    expect([0, 1, CARDS, CARDS + 1, 19].map(pageCount)).toEqual([1, 1, 1, 2, 3]);
  });

  it("measures names by their width", () => {
    expect(isLong("Paper Lanterns")).toBe(false);
    expect(isLong("とても長い曲名のサンプルの歌")).toBe(true);
  });
});

describe("travel", () => {
  it("starts and ends exactly on the records, and takes longer for far ones", () => {
    expect(travel(-1, 5, 0)).toBe(-1);
    expect(travel(-1, 5, travelTime(-1, 5))).toBe(5);
    expect(travel(-1, 5, Infinity)).toBe(5);
    expect(travelTime(0, 1)).toBeGreaterThan(0.8); // long enough to be seen
    expect(travelTime(0, 5)).toBeGreaterThan(travelTime(0, 1));
    expect(travelTime(0, 11)).toBeLessThan(2.5);
  });

  it("never turns back on the way", () => {
    let last = 4;
    for (let at = 0; at < 2.4; at += 1 / 60) {
      const now = travel(4, 1, at);
      expect(now).toBeLessThanOrEqual(last);
      last = now;
    }
  });
});

// The part of the floor a record takes up, seen from above.
const ends = (offset: number, rack: ReturnType<typeof rackFor>) => {
  const { x, z, yaw } = poseAt(offset, rack);
  const [dx, dz] = [Math.cos(yaw) * RADIUS, -Math.sin(yaw) * RADIUS];
  return [{ x: x - dx, z: z - dz }, { x: x + dx, z: z + dz }];
};
const side = (p: { x: number; z: number }, [a, b]: { x: number; z: number }[]) => Math.sign((b.x - a.x) * (p.z - a.z) - (b.z - a.z) * (p.x - a.x));
const cross = (p: { x: number; z: number }[], q: { x: number; z: number }[]) => side(p[0], q) !== side(p[1], q) && side(q[0], p) !== side(q[1], p);

describe("poseAt", () => {
  it.each([
    ["computer", 5.15, 6],
    ["computer, twelve months", 5.15, 12],
    ["phone", 2.7, 12],
  ])("%s: records stay inside the window and never cut through each other", (_, halfWidth, count) => {
    const rack = rackFor(halfWidth, count);
    expect(poseAt(count - 1, rack).x).toBeLessThanOrEqual(halfWidth - 0.6);
    for (let now = 0; now <= count - 1; now += 0.02)
      for (let i = 0; i + 1 < count; i++) expect(cross(ends(i - now, rack), ends(i + 1 - now, rack)), `${i} at ${now}`).toBe(false);
  });

  it("faces the viewer in the middle and stands edge-on beside it", () => {
    const rack = rackFor(5.15, 6);
    expect(poseAt(0, rack).x).toBeCloseTo(0);
    expect(poseAt(0, rack).yaw).toBeCloseTo(0);
    expect(poseAt(-1, rack).yaw).toBeGreaterThan(1);
    expect(poseAt(1, rack).x).toBe(-poseAt(-1, rack).x);
  });
});
