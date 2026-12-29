import { describe, expect, it } from "vitest";

import type { TrackSummary } from "./api";
import { songsForTracks } from "./songs";
import type { Track } from "./tracklist";

const song = (id: number, extra: Partial<TrackSummary> = {}) =>
  ({ id, title: `曲${id}`, artists: [], tags: [], spotify_url: `https://open.spotify.com/track/s${id}`, ...extra }) as unknown as TrackSummary;
const track = (source?: Track["song"]): Track => ({ no: "A1", side: "A", title: "", value: "", detail: [], song: source });
const uris = (songs: { uri: string }[]) => songs.map((s) => s.uri).sort();

describe("songsForTracks", () => {
  const liked = [song(1, { tags: ["夜"] }), song(2, { artists: ["歌手A"] }), song(3), song(4, { spotify_url: null })];
  const unrated = [song(9)];

  it("plays songs the finding was drawn from", () => {
    const [byTag, byArtist, byId, waiting, any] = songsForTracks(
      [track({ from: "tag", name: "夜" }), track({ from: "artist", name: "歌手A" }), track({ from: "ids", ids: [3, 4, 99] }), track({ from: "unrated" }), track()],
      liked,
      unrated,
    );
    expect(uris(byTag)).toEqual(["spotify:track:s1"]);
    expect(uris(byArtist)).toEqual(["spotify:track:s2"]);
    expect(uris(byId)).toEqual(["spotify:track:s3"]); // 4 has no Spotify link
    expect(uris(waiting)).toEqual(["spotify:track:s9"]);
    expect(uris(any)).toEqual(["spotify:track:s1", "spotify:track:s2", "spotify:track:s3"]);
  });

  it("falls back to any liked song, and to silence without one", () => {
    expect(songsForTracks([track({ from: "tag", name: "朝" })], liked, [])[0]).toHaveLength(3);
    expect(songsForTracks([track(), track({ from: "unrated" })], [song(4, { spotify_url: null })], [])).toEqual([[], []]);
  });

  it("starts neighbouring tracks with different songs", () => {
    for (let i = 0; i < 20; i++) {
      const first = songsForTracks([track(), track(), track()], liked, []).map((s) => s[0].uri);
      expect(new Set(first).size).toBe(3);
    }
  });
});
