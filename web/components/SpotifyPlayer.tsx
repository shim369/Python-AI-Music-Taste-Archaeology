const TRACK_URL = /^https:\/\/open\.spotify\.com\/track\/([A-Za-z0-9]+)/;

export function spotifyTrackId(url: string | null): string | null {
  return url?.match(TRACK_URL)?.[1] ?? null;
}

// Spotify's embedded player needs no API key or account link. Give it a per-track key:
// changing the src of a live iframe would add an entry to the browser history.
export default function SpotifyPlayer({ url, title }: { url: string | null; title: string }) {
  const id = spotifyTrackId(url);
  if (!id) return null;
  return (
    <iframe
      className="spotify-player"
      src={`https://open.spotify.com/embed/track/${id}`}
      title={`Spotifyプレーヤー: ${title}`}
      height={152}
      allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture"
    />
  );
}
