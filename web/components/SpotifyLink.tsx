const SPOTIFY = "https://open.spotify.com/";

// Policy II.4.2: metadata has to come with a link back to the song on Spotify. This is the small
// arrow at the end of a song in a list, next to the button that plays or opens it here.
export default function SpotifyLink({ url, title }: { url: string | null; title: string }) {
  if (!url?.startsWith(SPOTIFY)) return null;
  return (
    <a className="open-spotify" href={url} target="_blank" rel="noreferrer" title="Spotifyで開く" aria-label={`「${title}」をSpotifyで開く`}>
      <svg viewBox="0 0 12 12" aria-hidden="true">
        <path d="M4 2.5h5.5V8M9.5 2.5l-7 7" />
      </svg>
    </a>
  );
}
