"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import type { TrackSummary } from "@/lib/api";
import { spotifyTrackId } from "./SpotifyPlayer";

// The parts of Spotify's iFrame API used here (developer.spotify.com/documentation/embeds).
interface SpotifyController {
  addListener(event: "playback_update", listener: (e: { data: { isPaused: boolean } }) => void): void;
  loadUri(uri: string): void;
  resume(): void;
  pause(): void;
  destroy(): void;
}

interface SpotifyIframeApi {
  createController(element: HTMLElement, options: { uri: string; width: string; height: number }, callback: (controller: SpotifyController) => void): void;
}

declare global {
  interface Window {
    onSpotifyIframeApiReady?: (api: SpotifyIframeApi) => void;
  }
}

let iframeApi: Promise<SpotifyIframeApi> | null = null;

// The script calls the global callback only once, so every player shares one promise.
function loadIframeApi(): Promise<SpotifyIframeApi> {
  iframeApi ??= new Promise((resolve, reject) => {
    window.onSpotifyIframeApiReady = resolve;
    const script = document.createElement("script");
    script.src = "https://open.spotify.com/embed/iframe-api/v1";
    script.onerror = () => {
      iframeApi = null;
      script.remove();
      reject(new Error("Spotify iFrame API failed to load"));
    };
    document.body.append(script);
  });
  return iframeApi;
}

function shuffle<T>(items: T[]): T[] {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

// Plays the tracks rated 好き, in random order.
export default function LikedPlayer({ tracks, onPlayingChange }: { tracks: TrackSummary[]; onPlayingChange: (playing: boolean) => void }) {
  const [uris] = useState(() =>
    shuffle(
      tracks.flatMap((t) => {
        const id = spotifyTrackId(t.spotify_url);
        return id ? [`spotify:track:${id}`] : [];
      }),
    ),
  );
  const slot = useRef<HTMLDivElement>(null);
  const controller = useRef<SpotifyController | null>(null);
  const index = useRef(0);
  const [ready, setReady] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [failed, setFailed] = useState(false);

  // The embed is created up front so that the play click reaches it directly.
  useEffect(() => {
    const container = slot.current;
    if (!container) return;
    let alive = true;
    // Spotify replaces this element with its iframe, so React must not own it.
    const element = document.createElement("div");
    container.append(element);
    index.current = 0;
    loadIframeApi().then(
      (api) => {
        if (!alive) return;
        api.createController(element, { uri: uris[0], width: "100%", height: 80 }, (created) => {
          if (!alive) return created.destroy();
          controller.current = created;
          created.addListener("playback_update", (e) => setPlaying(!e.data.isPaused));
          setReady(true);
        });
      },
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
      controller.current?.destroy();
      controller.current = null;
      container.replaceChildren();
    };
  }, [uris]);

  useEffect(() => onPlayingChange(playing), [playing, onPlayingChange]);

  function next() {
    index.current = (index.current + 1) % uris.length;
    controller.current?.loadUri(uris[index.current]);
    controller.current?.resume();
  }

  if (uris.length === 0) {
    return (
      <p className="liked-player meta small">
        「好き」と評価した Spotify の曲がまだありません。<Link href="/queue">評価する</Link>
      </p>
    );
  }

  return (
    <div className="liked-player">
      <div className="liked-controls">
        <button type="button" className="primary" disabled={!ready || playing} onClick={() => controller.current?.resume()}>
          ▶ 好きな曲を再生
        </button>
        <button type="button" className="secondary" disabled={!playing} onClick={() => controller.current?.pause()}>
          ■ 停止
        </button>
        {uris.length > 1 && (
          <button type="button" className="secondary" disabled={!ready} onClick={next}>
            次の曲
          </button>
        )}
      </div>
      {failed && <p className="form-error">Spotify のプレーヤーを読み込めませんでした。</p>}
      <div ref={slot} className="liked-embed" />
    </div>
  );
}
