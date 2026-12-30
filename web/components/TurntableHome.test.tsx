// @vitest-environment jsdom
import gsap from "gsap";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TrackSummary } from "@/lib/api";
import type { Track } from "@/lib/songs";
import type { PlaybackUpdate } from "@/lib/spotifyEmbed";
import TurntableHome from "./TurntableHome";

vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="turntable" /> }));

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));

const track = (no: number, name: string, label: string): Track => ({
  no,
  uri: `spotify:track:${name}`,
  label,
  answered: false,
  track: { id: no, title: `曲${name}`, artists: ["歌手"], verdict: "unrated" } as unknown as TrackSummary,
});
const tracks = [track(1, "aaa", "#夜に聴く"), track(2, "ccc", "評価待ち"), track(3, "bbb", "もう一度")];

let update: (e: PlaybackUpdate) => void;
let ready: () => void;
let loads = true; // false: the test says when the player has loaded
const player = {
  addListener: vi.fn((event: string, listener: (e?: unknown) => void) => {
    if (event !== "ready") return void (update = listener);
    ready = listener;
    if (loads) ready();
  }),
  loadUri: vi.fn(() => void (loads && ready())),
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

// A window 1000 high on a section 1800 high: 800 to scroll, and the needle lands at 720.
async function scrollTo(y: number) {
  await act(async () => {
    Object.defineProperty(window, "scrollY", { configurable: true, value: y });
    window.dispatchEvent(new Event("scroll"));
  });
}

function setActivated(value: boolean) {
  Object.defineProperty(navigator, "userActivation", { configurable: true, value: { hasBeenActive: value } });
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  loads = true;
  // jsdom has no WebGL; the page then shows the track list alone.
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as never;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  setActivated(true);
  Object.defineProperty(window, "innerHeight", { configurable: true, value: 1000 });
  Object.defineProperty(window, "scrollY", { configurable: true, value: 0 });
  Object.defineProperty(HTMLElement.prototype, "offsetHeight", { configurable: true, value: 1800 });
  window.scrollTo = vi.fn((to: ScrollToOptions | number) => {
    Object.defineProperty(window, "scrollY", { configurable: true, value: typeof to === "number" ? 0 : to.top });
    window.dispatchEvent(new Event("scroll"));
  }) as never;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
  vi.useRealTimers();
});

async function render(record = tracks) {
  await act(async () => root.render(<TurntableHome day="2026-12-29" tracks={record} />));
  await act(async () => window.onSpotifyIframeApiReady?.({ createController } as never));
}

const sleep = (ms: number) => act(async () => void vi.advanceTimersByTime(ms));
const report = (isPaused: boolean, position = 5000) => act(async () => update({ data: { isPaused, position, duration: 30000 } }));
const rows = () => container.querySelectorAll<HTMLButtonElement>("button.track");
const currentRow = () => container.querySelector("[aria-current]")?.textContent ?? "";
const cue = () => container.querySelector<HTMLButtonElement>("button.cue")!;
const section = () => container.querySelector("section") as HTMLElement;

const next = () => container.querySelector<HTMLButtonElement>("button.next")!;
// The song under the needle plays to its last second and stops.
async function playOut() {
  await report(false);
  await report(false, 29000);
  await report(true, 30000);
  await sleep(400);
}

// The visitor scrolls the needle onto the record.
async function land() {
  await scrollTo(800);
  await sleep(400);
}

describe("TurntableHome", () => {
  it("does not say that a song was chosen for its artist", async () => {
    await render([track(1, "aaa", "好きなアーティスト")]);
    expect([...rows()].map((r) => r.textContent)).toEqual(["1曲aaa 歌手"]);
  });

  it("shows the songs and nothing to rate, count or explain", async () => {
    setReducedMotion(true);
    await render();
    expect(container.querySelector("h1")?.innerHTML).toBe("今日の盤に、針を落とす。"); // one line
    expect([...rows()].map((r) => r.textContent)).toEqual(["1曲aaa 歌手#夜に聴く", "2曲ccc 歌手", "3曲bbb 歌手もう一度"]);
    expect(container.textContent).not.toMatch(/好き|普通|評価|次へ|聴き終わり|SIDE|スクロール|%/);
    expect(next().getAttribute("aria-label")).toBe("次へ");
  });

  it("waits with the arm on its rest until the needle is scrolled onto the record", async () => {
    setReducedMotion(true);
    await render();
    await sleep(5000);
    expect(section().className).toContain("is-parked");
    expect(next().disabled).toBe(true);
    await scrollTo(600); // on its way
    await sleep(5000);
    expect(currentRow()).toBe("");
    expect(player.resume).not.toHaveBeenCalled();

    await land();
    expect(section().className).not.toContain("is-parked");
    expect(currentRow()).toContain("曲aaa");
    expect(player.loadUri).not.toHaveBeenCalled(); // the player was created with it
    expect(player.resume).toHaveBeenCalledTimes(1);
  });

  it("starts at the top even when the browser remembers a place further down", async () => {
    setReducedMotion(true);
    Object.defineProperty(window, "scrollY", { configurable: true, value: 800 });
    await render();
    await sleep(1000);
    expect(window.scrollY).toBe(0);
    expect(player.resume).not.toHaveBeenCalled();
  });

  it("plays only once the arm has come over and down", async () => {
    setReducedMotion(false);
    await render();
    await scrollTo(800);
    await sleep(1000);
    expect(player.resume).not.toHaveBeenCalled();
    // gsap keeps its own clock, so the test takes the arm to the end of its way.
    await act(async () => gsap.globalTimeline.getChildren().forEach((move) => (move as gsap.core.Tween).progress(1)));
    await sleep(400);
    expect(player.resume).toHaveBeenCalledTimes(1);
    expect(currentRow()).toContain("曲aaa");
  });

  it("stops when scrolled back up and plays on from there when it lands again", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await act(async () => next().click());
    await sleep(400);
    await report(false);
    await scrollTo(760); // a slight touch does not lift it
    expect(player.pause).not.toHaveBeenCalled();

    await scrollTo(100);
    expect(player.pause).toHaveBeenCalledTimes(1);
    await report(true);
    await land();
    expect(currentRow()).toContain("曲ccc");
    expect(player.loadUri).toHaveBeenCalledTimes(1); // not loaded again, so it goes on where it stopped
    expect(player.resume).toHaveBeenCalledTimes(3);
  });

  it("brings the needle down for the round button and for a song in the list", async () => {
    setReducedMotion(true);
    await render();
    await act(async () => cue().click());
    await sleep(400);
    expect(window.scrollY).toBe(800);
    expect(currentRow()).toContain("曲aaa");
    await scrollTo(0);
    await act(async () => rows()[2].click());
    await sleep(400);
    expect(currentRow()).toContain("曲bbb");
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:bbb");
  });

  it("follows when play is pressed inside the Spotify player", async () => {
    setReducedMotion(true);
    await render();
    await sleep(3000);
    await report(false);
    await sleep(400);
    expect(section().className).not.toContain("is-parked");
    expect(currentRow()).toContain("曲aaa");
    expect(player.pause).not.toHaveBeenCalled();
  });

  it("goes to the next song on request, but not past the last", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await report(false);
    await act(async () => next().click());
    await sleep(400);
    expect(currentRow()).toContain("曲ccc");
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:ccc");
    await act(async () => next().click());
    expect(currentRow()).toContain("曲bbb");
    expect(next().disabled).toBe(true);
  });

  it("goes on by itself at the end of a song, and stops after the last", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await playOut();
    expect(currentRow()).toContain("曲ccc");
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:ccc");
    await playOut();
    expect(currentRow()).toContain("曲bbb");
    expect(player.resume).toHaveBeenCalledTimes(3);
    await playOut();
    expect(currentRow()).toContain("曲bbb");
    expect(player.resume).toHaveBeenCalledTimes(3);

    // Asked again, the last song starts over.
    await act(async () => cue().click());
    await sleep(400);
    expect(player.loadUri).toHaveBeenCalledTimes(3);
    expect(player.resume).toHaveBeenCalledTimes(4);
  });

  it("moves one song only when the old one ends just as the next is asked for", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await report(false, 29000);
    await act(async () => next().click());
    await report(true, 30000);
    await sleep(400);
    expect(currentRow()).toContain("曲ccc");
    expect(player.resume).toHaveBeenCalledTimes(2);
  });

  it("stops when the needle is lifted, and plays again on another track", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await report(false);
    expect(section().className).toContain("is-playing");
    expect(container.querySelector("[role=status]")?.textContent).toBe("1 曲aaa を再生中");

    await act(async () => cue().click());
    expect(player.pause).toHaveBeenCalledTimes(1);
    await report(true);
    expect(section().className).not.toContain("is-playing");
    await sleep(5000);
    expect(player.resume).toHaveBeenCalledTimes(1); // stays up until asked

    await act(async () => rows()[2].click());
    await sleep(400);
    expect(player.loadUri).toHaveBeenLastCalledWith("spotify:track:bbb");
    expect(player.resume).toHaveBeenCalledTimes(2);
  });

  it("does not load the songs that are only passed over", async () => {
    setReducedMotion(true);
    await render();
    await scrollTo(800);
    await sleep(100);
    await act(async () => next().click());
    await sleep(100);
    await act(async () => next().click());
    await sleep(400);
    expect(player.resume).toHaveBeenCalledTimes(1);
    expect(player.loadUri).not.toHaveBeenCalledWith("spotify:track:ccc");
  });

  it("shows that sound is waiting when the browser blocks it, and starts on the next tap", async () => {
    setReducedMotion(true);
    setActivated(false);
    await render();
    await scrollTo(800);
    await sleep(1600);
    expect(section().className).toContain("is-waiting");
    expect(player.resume).toHaveBeenCalledTimes(1);
    expect(container.querySelector("button.tap-to-play")).not.toBeNull();

    setActivated(true);
    await act(async () => void document.body.dispatchEvent(new Event("pointerup", { bubbles: true })));
    expect(player.resume).toHaveBeenCalledTimes(2);
    await report(false);
    expect(section().className).not.toContain("is-waiting");
    expect(container.querySelector("button.tap-to-play")).toBeNull();
  });

  it("does not take a player that is still loading for a blocked one", async () => {
    setReducedMotion(true);
    loads = false;
    await render();
    await land();
    await sleep(9000);
    expect(section().className).not.toContain("is-waiting");
    await act(async () => ready());
    await report(false);
    await sleep(6000);
    expect(section().className).toContain("is-playing");
    expect(section().className).not.toContain("is-waiting");
  });

  it("counts from the moment the player has loaded when the browser blocks it", async () => {
    setReducedMotion(true);
    setActivated(false);
    loads = false;
    await render();
    await land();
    await sleep(3000);
    expect(section().className).not.toContain("is-waiting");
    await act(async () => ready());
    await sleep(1300);
    expect(section().className).toContain("is-waiting");
  });

  it("asks for a tap in the end when the player never loads", async () => {
    setReducedMotion(true);
    loads = false;
    await render();
    await land();
    await sleep(20500);
    expect(section().className).toContain("is-waiting");
  });

  it("points at the Spotify player when even a tap does not start it", async () => {
    setReducedMotion(true);
    await render();
    await scrollTo(800);
    await sleep(5400);
    await act(async () => void document.body.dispatchEvent(new Event("pointerup", { bubbles: true })));
    await sleep(5100);
    expect(section().className).toContain("is-stuck");
  });

  it("lifts the needle when the song is paused inside the Spotify player", async () => {
    setReducedMotion(true);
    await render();
    await land();
    await report(false);
    await sleep(3000);
    await report(true);
    expect(cue().getAttribute("aria-label")).toBe("針を落として再生");
    expect(currentRow()).toContain("曲aaa");
  });
});
