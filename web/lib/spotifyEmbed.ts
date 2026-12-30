// The parts of Spotify's iFrame API used here (developer.spotify.com/documentation/embeds).

export interface PlaybackUpdate {
  data: { isPaused: boolean; position?: number; duration?: number };
}

export interface SpotifyController {
  addListener(event: "playback_update", listener: (e: PlaybackUpdate) => void): void;
  addListener(event: "ready", listener: () => void): void; // every loaded song; commands wait in a queue until then
  loadUri(uri: string): void;
  resume(): void;
  pause(): void;
  destroy(): void;
}

export interface SpotifyIframeApi {
  createController(element: HTMLElement, options: { uri: string; width: string; height: number }, callback: (controller: SpotifyController) => void): void;
}

declare global {
  interface Window {
    onSpotifyIframeApiReady?: (api: SpotifyIframeApi) => void;
  }
}

let iframeApi: Promise<SpotifyIframeApi> | null = null;

// The script calls the global callback only once, so every player shares one promise.
export function loadIframeApi(): Promise<SpotifyIframeApi> {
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
