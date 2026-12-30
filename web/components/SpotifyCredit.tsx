"use client";

import { useEffect, useRef, useState } from "react";

// Policy II.4.1 and the design guidelines: content from Spotify is attributed with Spotify's
// logo, at least 70px wide, with half the height of its icon left clear around it. Pages with
// the embedded player show the logo in the player.
//
// The file is the black full logo from Spotify's design guidelines. Until it is in
// web/public, the name stands in for it.
export const LOGO = "/spotify-logo.svg";

export default function SpotifyCredit() {
  const logo = useRef<HTMLImageElement>(null);
  const [missing, setMissing] = useState(false);
  // The image may have failed before React attached its handler.
  useEffect(() => {
    const image = logo.current;
    if (image?.complete && image.naturalWidth === 0) setMissing(true);
  }, []);

  return (
    <a className="spotify-credit" href="https://open.spotify.com/" target="_blank" rel="noreferrer">
      <span>楽曲情報・ジャケット画像の提供元{missing && ": Spotify"}</span>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {!missing && <img ref={logo} src={LOGO} alt="Spotify" onError={() => setMissing(true)} />}
    </a>
  );
}
