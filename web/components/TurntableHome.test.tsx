// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TrackSummary } from "@/lib/api";
import type { PlaybackUpdate } from "@/lib/spotifyEmbed";
import type { Track } from "@/lib/tracklist";
import TurntableHome from "./TurntableHome";

vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="turntable" /> }));

const tracks: Track[] = [
  { no: "A1", side: "A", title: "好き率", value: "54%", detail: ["評価した56曲のうち30曲が「好き」"] },
  { no: "A2", side: "A", title: "評価待ち", value: "64曲", detail: ["まだ評価していない曲", "評価すると分析が増えます"], song: { from: "unrated" } },
  { no: "B1", side: "B", title: "歌手A", value: "83%", detail: ["評価した6曲の好き率"], fromSpotify: true, song: { from: "artist", name: "歌手A" } },
];
const song = (id: string, artist = "歌手B") =>
  ({ title: `曲${id}`, artists: [artist], tags: [], spotify_url: `https://open.spotify.com/track/${id}` }) as unknown as TrackSummary;

let update: (e: PlaybackUpdate) => void;
const player = {
  addListener: vi.fn((_: string, listener: typeof update) => void (update = listener)),
  loadUri: vi.fn(),
  resume: vi.fn(),
  pause: vi.fn(),
  destroy: vi.fn(),
};
// The script's promise is shared by the whole module, so one API object serves every test.
const createController = vi.fn((_element: HTMLElement, _options: { uri: string }, callback: (c: typeof player) => void) => callback(player));

let container: HTMLDivElement;
let root: Root;

function setReducedMotion(reduced: boolean) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: reduced && query.includes("reduce"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
}

function setActivated(value: boolean) {
  Object.defineProperty(navigator, "userActivation", { configurable: true, value: { hasBeenActive: value } });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  vi.spyOn(Math, "random").mockReturnValue(0.99); // keeps the songs in their given order
  // jsdom has no WebGL; the page then shows the track list alone.
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as never;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  setActivated(true);
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
  vi.useRealTimers();
});

async function render({ liked = [] as TrackSummary[], unrated = [] as TrackSummary[] } = {}) {
  await act(async () => root.render(<TurntableHome tracks={tracks} liked={liked} unrated={unrated} />));
  await act(async () => window.onSpotifyIframeApiReady?.({ createController } as never));
}

const sleep = (ms: number) => act(async () => void vi.advanceTimersByTime(ms));
const report = (isPaused: boolean) => act(async () => update({ data: { isPaused, position: 5000, duration: 30000 } }));
const rows = () => container.querySelectorAll<HTMLButtonElement>("button.track");
const cue = () => container.querySelector<HTMLButtonElement>("button.cue")!;
const section = () => container.querySelector("section") as HTMLElement;

describe("TurntableHome", () => {
  it("lists both sides without any words on how to use it", async () => {
    setReducedMotion(false);
    await render({ liked: [song("aaa")] });

    expect([...container.querySelectorAll("h2")].map((h) => h.textContent)).toEqual(["SIDE A", "SIDE B"]);
    expect(rows()).toHaveLength(3);
    expect(container.textContent).not.toMatch(/スクロール|再生位置|次の曲目/);
    expect(section().className).toContain("is-parked");
    expect(section().style.height).toBe("500vh");
    expect(cue().getAttribute("aria-label")).toBe("針を落として再生");
  });

  it("stays silent until the needle is put on a track, with reduced motion too", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa")] });
    await sleep(5000);
    expect(container.querySelector("[aria-current]")).toBeNull();
    expect(player.resume).not.toHaveBeenCalled();
    expect(section().style.height).toBe("");
  });

  it("plays the song of the track the needle lands on, and stops when it is lifted", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa"), song("bbb", "歌手A")], unrated: [song("ccc")] });

    await act(async () => rows()[2].click());
    await sleep(400);
    expect(rows()[2].getAttribute("aria-current")).toBe("true");
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:bbb");
    expect(player.resume).toHaveBeenCalledTimes(1);
    await report(false);
    expect(section().className).toContain("is-playing");
    expect(container.querySelector("[role=status]")?.textContent).toBe("B1 歌手A: 曲bbb を再生中");

    await act(async () => cue().click());
    expect(player.pause).toHaveBeenCalledTimes(1);
    await report(true);
    expect(section().className).not.toContain("is-playing");
    await sleep(5000);
    expect(player.resume).toHaveBeenCalledTimes(1); // stays up until asked

    // Another track is a new landing, so it plays again.
    await act(async () => rows()[1].click());
    await sleep(400);
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:ccc");
    expect(player.resume).toHaveBeenCalledTimes(2);
  });

  it("skips the songs in between when the needle only passes over them", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa"), song("bbb", "歌手A")], unrated: [song("ccc")] });
    await act(async () => rows()[0].click());
    await sleep(100);
    await act(async () => rows()[1].click());
    await sleep(100);
    await act(async () => rows()[2].click());
    await sleep(400);
    expect(player.resume).toHaveBeenCalledTimes(1);
    expect(player.loadUri).not.toHaveBeenCalledWith("spotify:track:ccc");
  });

  it("shows that sound is waiting when the browser blocks it, and starts on the next tap", async () => {
    setReducedMotion(true);
    setActivated(false);
    await render({ liked: [song("aaa")] });
    await act(async () => rows()[0].click());
    await sleep(1600);
    expect(section().className).toContain("is-waiting");
    expect(player.resume).toHaveBeenCalledTimes(1);

    setActivated(true);
    await act(async () => void document.body.dispatchEvent(new Event("pointerup", { bubbles: true })));
    expect(player.resume).toHaveBeenCalledTimes(2);
    await report(false);
    expect(section().className).not.toContain("is-waiting");
  });

  it("points at the Spotify player when even a tap does not start it", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa")] });
    await act(async () => rows()[0].click());
    await sleep(5400);
    await act(async () => void document.body.dispatchEvent(new Event("pointerup", { bubbles: true })));
    await sleep(5100);
    expect(section().className).toContain("is-stuck");
  });

  it("lifts the needle when the song is paused inside the Spotify player", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa")] });
    await act(async () => rows()[0].click());
    await sleep(400);
    await report(false);
    await sleep(3000);
    await report(true);
    expect(cue().getAttribute("aria-label")).toBe("針を落として再生");
    expect(rows()[0].getAttribute("aria-current")).toBe("true");
  });

  it("moves to another song on request", async () => {
    setReducedMotion(true);
    await render({ liked: [song("aaa"), song("bbb")] });
    const skip = container.querySelector<HTMLButtonElement>("button.skip")!;
    expect(skip.disabled).toBe(true);
    await act(async () => rows()[0].click());
    await sleep(400);
    await report(false);
    const before = createController.mock.calls[0][1].uri;
    await act(async () => skip.click());
    await sleep(400);
    expect(player.loadUri).toHaveBeenCalledTimes(1);
    expect(player.loadUri.mock.calls[0][0]).not.toBe(before);
  });

  it("offers rating instead of a player when no song can be played", async () => {
    setReducedMotion(false);
    await render();
    expect(container.querySelector("button.cue")).toBeNull();
    expect(container.querySelector('a[href="/queue"]')).not.toBeNull();
  });
});
