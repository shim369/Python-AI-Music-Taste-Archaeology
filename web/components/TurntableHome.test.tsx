// @vitest-environment jsdom
import gsap from "gsap";
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TrackSummary, Verdict } from "@/lib/api";
import type { Track } from "@/lib/songs";
import type { PlaybackUpdate } from "@/lib/spotifyEmbed";
import TurntableHome from "./TurntableHome";

vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="turntable" /> }));

const answerDaily = vi.fn((_id: number, _verdict: Verdict) => Promise.resolve());
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: { answerDaily: (id: number, verdict: Verdict) => answerDaily(id, verdict) },
}));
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

async function render(record = tracks) {
  await act(async () => root.render(<TurntableHome day="2026-12-29" tracks={record} />));
  await act(async () => window.onSpotifyIframeApiReady?.({ createController } as never));
}

const sleep = (ms: number) => act(async () => void vi.advanceTimersByTime(ms));
const report = (isPaused: boolean, position = 5000) => act(async () => update({ data: { isPaused, position, duration: 30000 } }));
const rows = () => container.querySelectorAll<HTMLButtonElement>("button.track");
const verdict = (v: Verdict) => container.querySelector<HTMLButtonElement>(`.verdicts .${v}`)!;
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

describe("TurntableHome", () => {
  it("lists the songs once, on one side, without any words on how to use it", async () => {
    setReducedMotion(true);
    await render();
    expect([...rows()].map((r) => r.textContent)).toEqual(["1曲aaa 歌手#夜に聴く", "2曲ccc 歌手評価待ち", "3曲bbb 歌手もう一度"]);
    expect(container.textContent).not.toMatch(/SIDE|好き率|%|pt/);
    expect(container.textContent).not.toMatch(/スクロール|再生位置/);
  });

  it("starts by itself with the song at the top, also when that one is rated", async () => {
    setReducedMotion(true);
    await render([{ ...tracks[0], answered: true, track: { ...tracks[0].track, verdict: "like" } }, tracks[1], tracks[2]]);
    await sleep(400);
    expect(currentRow()).toContain("曲aaa");
    expect(player.loadUri).not.toHaveBeenCalled(); // the player was created with it
    expect(player.resume).toHaveBeenCalledTimes(1);
  });

  it("brings the arm over first, then plays", async () => {
    setReducedMotion(false);
    await render();
    await sleep(1000);
    expect(rows()[0].hasAttribute("aria-current")).toBe(false);
    expect(player.resume).not.toHaveBeenCalled();
    // gsap keeps its own clock, so the test takes the arm to the end of its way.
    await act(async () => gsap.globalTimeline.getChildren().forEach((move) => (move as gsap.core.Tween).progress(1)));
    await sleep(400);
    expect(player.resume).toHaveBeenCalledTimes(1);
    expect(currentRow()).toContain("曲aaa");
  });

  it("goes to the next song on request, but not past the last", async () => {
    setReducedMotion(true);
    await render();
    await sleep(400);
    await report(false);
    expect(next().textContent).toBe("次へ");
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
    await sleep(400);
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
    await sleep(400);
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
    await sleep(400);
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

  it("points at the Spotify player when even a tap does not start it", async () => {
    setReducedMotion(true);
    await render();
    await sleep(5400);
    await act(async () => void document.body.dispatchEvent(new Event("pointerup", { bubbles: true })));
    await sleep(5100);
    expect(section().className).toContain("is-stuck");
  });

  it("lifts the needle when the song is paused inside the Spotify player", async () => {
    setReducedMotion(true);
    await render();
    await sleep(400);
    await report(false);
    await sleep(3000);
    await report(true);
    expect(cue().getAttribute("aria-label")).toBe("針を落として再生");
    expect(currentRow()).toContain("曲aaa");
  });

  it("stamps the verdict and lets the song play on, whatever it is", async () => {
    setReducedMotion(true);
    await render();
    await sleep(400);
    await report(false);
    for (const [v, label] of [["like", "好き"], ["dislike", "好きではない"]] as const) {
      await act(async () => verdict(v).click());
      expect(answerDaily).toHaveBeenLastCalledWith(1, v);
      expect(verdict(v).getAttribute("aria-pressed")).toBe("true");
      expect(rows()[0].querySelector(".mark")?.textContent).toBe(label);
      await sleep(3000);
      expect(currentRow()).toContain("曲aaa");
    }
    expect(player.pause).not.toHaveBeenCalled();
    expect(player.resume).toHaveBeenCalledTimes(1);
  });

  it("says so once every song is rated", async () => {
    setReducedMotion(true);
    await render();
    for (const row of rows()) {
      expect(container.querySelector("h1")?.textContent).toBe("今日の盤に、針を落とす。");
      await act(async () => row.click());
      await act(async () => verdict("neutral").click());
    }
    expect(container.querySelector("h1")?.textContent).toBe("今日の盤は、聴き終わり。");
  });

  it("takes the stamp back when saving fails", async () => {
    setReducedMotion(true);
    answerDaily.mockRejectedValueOnce(new Error("offline"));
    await render();
    await act(async () => verdict("like").click());
    expect(rows()[0].querySelector(".mark")).toBeNull();
    expect(container.querySelector("[role=alert]")?.textContent).toBe("サーバーに接続できませんでした。");
  });
});
