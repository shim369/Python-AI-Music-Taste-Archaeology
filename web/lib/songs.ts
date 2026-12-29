// Decides which song sounds at each position on the record. The tracks on the record are
// findings ("好き率", a tag, an artist, ...), so each one plays a song it was drawn from.

import type { TrackSummary } from "./api";
import type { Track } from "./tracklist";

// Where a record track takes its song from. `liked` narrows the songs rated 好き.
export type SongSource =
  | { from: "liked" }
  | { from: "unrated" }
  | { from: "tag"; name: string }
  | { from: "artist"; name: string }
  | { from: "ids"; ids: number[] };

const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

export interface Song {
  uri: string;
  title: string;
}

function toSong(t: TrackSummary): Song[] {
  const id = spotifyTrackId(t.spotify_url);
  return id ? [{ uri: `spotify:track:${id}`, title: t.title }] : [];
}

function shuffle<T>(items: T[], random: () => number): T[] {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

function candidates(source: SongSource | undefined, liked: TrackSummary[], unrated: TrackSummary[]): TrackSummary[] {
  switch (source?.from) {
    case "unrated":
      return unrated;
    case "tag":
      return liked.filter((t) => t.tags.includes(source.name));
    case "artist":
      return liked.filter((t) => t.artists.includes(source.name));
    case "ids":
      return liked.filter((t) => source.ids.includes(t.id));
    default:
      return liked;
  }
}

// One shuffled list of songs per record track, first song first. A finding with no
// playable song of its own falls back to any liked song. Neighbouring tracks start with
// different songs whenever there are enough of them.
export function songsForTracks(tracks: Track[], liked: TrackSummary[], unrated: TrackSummary[], random: () => number = Math.random): Song[][] {
  const used = new Set<string>();
  return tracks.map((track) => {
    const own = candidates(track.song, liked, unrated).flatMap(toSong);
    const songs = shuffle(own.length > 0 ? own : liked.flatMap(toSong), random);
    const fresh = songs.findIndex((s) => !used.has(s.uri));
    if (fresh > 0) songs.unshift(...songs.splice(fresh, 1));
    if (songs[0]) used.add(songs[0].uri);
    return songs;
  });
}
