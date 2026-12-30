// Policy II.4.1 and the design guidelines: content from Spotify is attributed with Spotify's
// logo, at least 70px wide, with half the height of its icon left clear around it. Pages with
// the embedded player show the logo in the player.
//
// The file is the black full logo from Spotify's design guidelines (black, because the page is
// light), without the gray frame around it. Its shapes must stay as they are.
export const LOGO = "/spotify-logo.svg";

export default function SpotifyCredit() {
  return (
    <a className="spotify-credit" href="https://open.spotify.com/" target="_blank" rel="noreferrer">
      <span>楽曲情報・ジャケット画像の提供元</span>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={LOGO} alt="Spotify" width={418} height={115} />
    </a>
  );
}
