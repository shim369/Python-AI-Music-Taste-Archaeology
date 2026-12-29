// Lays the day's songs out on a record.

import type { DailySong } from "./api";

const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

export interface Track extends DailySong {
  no: number; // from 1
  uri: string;
}

export function pressRecord(songs: DailySong[]): Track[] {
  const playable = songs.flatMap((song) => {
    const id = spotifyTrackId(song.track.spotify_url);
    return id ? [{ ...song, uri: `spotify:track:${id}` }] : [];
  });
  return playable.map((song, i) => ({ ...song, no: i + 1 }));
}
