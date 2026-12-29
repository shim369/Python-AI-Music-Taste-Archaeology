import { describe, expect, it } from "vitest";

import type { TrackSummary } from "./api";
import { pressRecord } from "./songs";
import type { SongSource, Theme } from "./tracklist";

const song = (id: number, extra: Partial<TrackSummary> = {}) =>
  ({ id, title: `曲${id}`, artists: ["歌手"], tags: [], rated_at: null, spotify_url: `https://open.spotify.com/track/s${id}`, ...extra }) as unknown as TrackSummary;
const theme = (source: SongSource, side: Theme["side"] = "A"): Theme => ({ side, label: source.from, source });
const uris = (songs: { uri: string }[]) => songs.map((s) => s.uri).sort();

describe("pressRecord", () => {
  const liked = [song(1, { tags: ["夜"] }), song(2, { artists: ["歌手A", "歌手B"] }), song(3), song(4, { spotify_url: null }), song(5)];

  it("puts songs of each theme on the record, numbered by side", () => {
    const record = pressRecord(
      [theme({ from: "liked" }), theme({ from: "tag", name: "夜" }), theme({ from: "ids", ids: [3, 4, 99] }), theme({ from: "unrated" }), theme({ from: "artist", name: "歌手A" }, "B")],
      liked,
      [song(9)],
    );
    expect(record.map((t) => t.no)).toEqual(["A1", "A2", "A3", "A4", "B1"]);
    expect(uris(record[0].songs)).toEqual(["spotify:track:s1", "spotify:track:s2", "spotify:track:s3", "spotify:track:s5"]);
    expect(uris(record[1].songs)).toEqual(["spotify:track:s1"]);
    expect(uris(record[2].songs)).toEqual(["spotify:track:s3"]); // 4 has no Spotify link
    expect(uris(record[3].songs)).toEqual(["spotify:track:s9"]);
    expect(record[4].songs).toEqual([{ uri: "spotify:track:s2", title: "曲2", artists: "歌手A, 歌手B" }]);
  });

  it("opens every track with a different song", () => {
    for (let i = 0; i < 30; i++) {
      const record = pressRecord([theme({ from: "liked" }), theme({ from: "tag", name: "夜" }), theme({ from: "ids", ids: [1, 3] }), theme({ from: "recent" }, "B")], liked, []);
      const opening = record.map((t) => t.songs[0].uri);
      expect(new Set(opening).size).toBe(4);
    }
  });

  it("skips to songs that do not open another track first", () => {
    const [any] = pressRecord([theme({ from: "liked" }), theme({ from: "tag", name: "夜" })], liked, []);
    expect(any.songs).toHaveLength(4);
    expect(any.songs[3].uri).toBe("spotify:track:s1");
  });

  it("leaves out themes without a song of their own", () => {
    const record = pressRecord([theme({ from: "tag", name: "朝" }), theme({ from: "liked" }), theme({ from: "recent" }, "B")], [song(1)], []);
    expect(record).toHaveLength(1);
    expect(pressRecord([theme({ from: "liked" })], [song(4, { spotify_url: null })], [])).toEqual([]);
  });

  it("takes the latest rated songs as the recent ones", () => {
    const many = Array.from({ length: 12 }, (_, i) => song(i, { rated_at: `2026-12-${String(i + 10)}T00:00:00Z` }));
    const [recent] = pressRecord([theme({ from: "recent" })], many, []);
    expect(recent.songs).toHaveLength(10);
    expect(uris(recent.songs)).not.toContain("spotify:track:s0");
  });
});
