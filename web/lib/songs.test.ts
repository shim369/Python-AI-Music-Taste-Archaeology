import { describe, expect, it } from "vitest";

import type { DailySong, TrackSummary } from "./api";
import { pressRecord } from "./songs";

const song = (id: number, url: string | null = `https://open.spotify.com/track/s${id}`) =>
  ({ track: { id, spotify_url: url } as unknown as TrackSummary, label: "評価待ち", answered: false }) satisfies DailySong;

describe("pressRecord", () => {
  it("numbers the songs in one list, in the order they were chosen", () => {
    expect(pressRecord([song(7), song(3), song(5)]).map((t) => [t.no, t.track.id])).toEqual([
      [1, 7],
      [2, 3],
      [3, 5],
    ]);
  });

  it("keeps only songs the player can play", () => {
    expect(pressRecord([song(1, null), song(2)]).map((t) => [t.no, t.uri])).toEqual([[1, "spotify:track:s2"]]);
  });
});
