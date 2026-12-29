// Lays the day's songs out on the two sides of a record.

import type { DailySong } from "./api";
import type { Side } from "./deck";

const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

export interface Track extends DailySong {
  no: string; // "A1", "B2", ...
  side: Side;
  uri: string;
}

// SIDE A takes the first half, and all of a record too short to turn over.
export function pressRecord(songs: DailySong[]): Track[] {
  const playable = songs.flatMap((song) => {
    const id = spotifyTrackId(song.track.spotify_url);
    return id ? [{ ...song, uri: `spotify:track:${id}` }] : [];
  });
  const a = playable.length > 3 ? Math.ceil(playable.length / 2) : playable.length;
  return playable.map((song, i) => ({ ...song, side: i < a ? "A" : "B", no: i < a ? `A${i + 1}` : `B${i - a + 1}` }));
}

// The next song to rate after `index`, then the ones passed over before it; -1 when all are rated.
export function nextUnanswered(answered: boolean[], index: number): number {
  const later = answered.indexOf(false, index + 1);
  return later >= 0 ? later : answered.indexOf(false);
}
