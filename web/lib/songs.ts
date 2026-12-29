// Puts songs on the record: every track is a real song, chosen by the track's theme (a tag,
// a month, an artist, ...).

import type { TrackSummary } from "./api";
import type { Side, SongSource, Theme } from "./tracklist";

const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;
const RECENT = 10; // songs that count as recently liked

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

export interface Song {
  uri: string;
  title: string;
  artists: string;
}

export interface Track {
  no: string; // "A1", "B2", ...
  side: Side;
  label: string; // the theme, e.g. "#夜に聴く"
  songs: Song[]; // at least one; the first one is on the record, the rest follow on skip
}

function toSong(t: TrackSummary): Song[] {
  const id = spotifyTrackId(t.spotify_url);
  return id ? [{ uri: `spotify:track:${id}`, title: t.title, artists: t.artists.join(", ") }] : [];
}

function shuffle<T>(items: T[], random: () => number): T[] {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

function candidates(source: SongSource, liked: TrackSummary[], unrated: TrackSummary[]): TrackSummary[] {
  switch (source.from) {
    case "unrated":
      return unrated;
    case "recent":
      return [...liked].sort((a, b) => (b.rated_at ?? "").localeCompare(a.rated_at ?? "")).slice(0, RECENT);
    case "tag":
      return liked.filter((t) => t.tags.includes(source.name));
    case "artist":
      return liked.filter((t) => t.artists.includes(source.name));
    case "ids":
      return liked.filter((t) => source.ids.includes(t.id));
    case "liked":
      return liked;
  }
}

// The record's tracks, each opening with a different song. Themes with few songs choose
// first, so that a wide one does not take their only song. A theme with no song of its own
// left is not on the record.
export function pressRecord(themes: Theme[], liked: TrackSummary[], unrated: TrackSummary[], random: () => number = Math.random): Track[] {
  const pools = themes.map((theme) => shuffle(candidates(theme.source, liked, unrated).flatMap(toSong), random));
  const used = new Set<string>();
  for (const songs of [...pools].sort((a, b) => a.length - b.length)) {
    const fresh = songs.findIndex((s) => !used.has(s.uri));
    if (fresh < 0) {
      songs.length = 0;
      continue;
    }
    songs.unshift(...songs.splice(fresh, 1));
    used.add(songs[0].uri);
  }
  // Songs that open another track come last, so a skip rarely repeats a title.
  const opens = ({ uri }: Song) => Number(used.has(uri));
  for (const [i, songs] of pools.entries()) pools[i] = [...songs.slice(0, 1), ...songs.slice(1).sort((a, b) => opens(a) - opens(b))];
  const count = { A: 0, B: 0 };
  return themes.flatMap(({ side, label }, i) => (pools[i].length > 0 ? [{ no: `${side}${++count[side]}`, side, label, songs: pools[i] }] : []));
}
