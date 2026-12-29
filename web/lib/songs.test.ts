import { describe, expect, it } from "vitest";

import type { DailySong, TrackSummary } from "./api";
import { nextUnanswered, pressRecord } from "./songs";

const song = (id: number, url: string | null = `https://open.spotify.com/track/s${id}`) =>
  ({ track: { id, spotify_url: url } as unknown as TrackSummary, label: "評価待ち", answered: false }) satisfies DailySong;
const numbers = (n: number) => pressRecord(Array.from({ length: n }, (_, i) => song(i))).map((t) => t.no);

describe("pressRecord", () => {
  it("fills SIDE A first and turns only a record long enough for it", () => {
    expect(numbers(6)).toEqual(["A1", "A2", "A3", "B1", "B2", "B3"]);
    expect(numbers(5)).toEqual(["A1", "A2", "A3", "B1", "B2"]);
    expect(numbers(3)).toEqual(["A1", "A2", "A3"]);
    expect(numbers(0)).toEqual([]);
  });

  it("keeps only songs the player can play", () => {
    expect(pressRecord([song(1, null), song(2)]).map((t) => [t.no, t.uri])).toEqual([["A1", "spotify:track:s2"]]);
  });
});

describe("nextUnanswered", () => {
  it("goes on, then back to songs passed over, then ends", () => {
    expect(nextUnanswered([false, true, false], 1)).toBe(2);
    expect(nextUnanswered([false, true, true], 1)).toBe(0);
    expect(nextUnanswered([true, true], 0)).toBe(-1);
  });
});
