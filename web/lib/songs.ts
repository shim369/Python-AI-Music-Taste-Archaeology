// Lays the day's songs out on a record.

import type { DailySong } from "./api";

const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

export function spotifyUri(url: string | null): string | null {
  const id = spotifyTrackId(url);
  return id && `spotify:track:${id}`;
}

export interface Track extends DailySong {
  no: number; // from 1
  uri: string;
}

export function pressRecord(songs: DailySong[]): Track[] {
  const playable = songs.flatMap((song) => {
    const uri = spotifyUri(song.track.spotify_url);
    return uri ? [{ ...song, uri }] : [];
  });
  return playable.map((song, i) => ({ ...song, no: i + 1 }));
}
