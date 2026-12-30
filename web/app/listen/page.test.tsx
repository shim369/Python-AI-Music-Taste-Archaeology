// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { NextPage, NextSong } from "@/lib/api";
import type { PlaybackUpdate } from "@/lib/spotifyEmbed";

const song = (n: number, over: Partial<NextSong> = {}): NextSong => ({
  spotify_id: `s${n}`,
  spotify_url: `https://open.spotify.com/track/s${n}`,
  title: `曲${n}`,
  artists: ["歌手"],
  image_url: `https://i.scdn.co/${n}`,
  track_id: n % 2 ? null : n,
  verdict: "unrated",
  reason: "好きなアーティスト",
  ...over,
});
const songs = (from: number, n: number) => Array.from({ length: n }, (_, i) => song(from + i));
const reply = (over: Partial<NextPage> = {}): NextPage => ({ songs: songs(1, 5), stations: [], spotify: "ok", gemini: false, ...over });

const next = vi.fn<(station: string | null, seen: string[]) => Promise<NextPage>>();
const answerNext = vi.fn<(id: string, verdict: string | null) => Promise<NextSong>>();
const generate = vi.fn(() => Promise.resolve({ created: 1, known: 0, dropped: 0 }));
let needed = 0;
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: {
    next: (station: string | null, seen: string[]) => next(station, seen),
    answerNext: (id: string, verdict: string | null) => answerNext(id, verdict),
    hypotheses: () => Promise.resolve({ preview: { needed, built: { payload: { tags: [{ name: "夜" }] }, withheld_tags: [] } }, hypotheses: [] }),
    generateHypotheses: () => generate(),
    logout: vi.fn(),
  },
}));
const router = { replace: vi.fn() }; // one object, like the real one
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/listen" }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

// Stands in for Spotify's player: keeps what it was told and reports back like the real one.
class Player {
  playing = false;
  constructor(public uri: string) {}
  listener: (e: PlaybackUpdate) => void = () => {};
  addListener(event: string, listener: (e: PlaybackUpdate) => void) {
    if (event === "playback_update") this.listener = listener;
  }
  report(isPaused: boolean, position = 1000) {
    this.playing = !isPaused;
    this.listener({ data: { isPaused, position, duration: 200_000 } });
  }
  loadUri(uri: string) {
    this.uri = uri;
  }
  resume() {
    this.report(false);
  }
  pause() {
    this.report(true);
  }
  destroy() {
    this.playing = false;
  }
}
const players: Player[] = [];
vi.mock("@/lib/spotifyEmbed", () => ({
  loadIframeApi: () =>
    Promise.resolve({
      createController(_: HTMLElement, { uri }: { uri: string }, done: (player: Player) => void) {
        players.push(new Player(uri));
        done(players.at(-1)!);
      },
    }),
}));

import ListenPage from "./page";

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  Object.defineProperty(navigator, "userActivation", { value: { hasBeenActive: true }, configurable: true });
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  players.length = 0;
  needed = 0;
  next.mockReset().mockImplementation((_, seen) => Promise.resolve(reply(seen.length ? { songs: songs(seen.length + 1, 5) } : {})));
  answerNext.mockReset().mockImplementation((id, verdict) => Promise.resolve(song(1, { spotify_id: id, verdict: (verdict ?? "unrated") as NextSong["verdict"] })));
  generate.mockClear();
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

const wait = (ms: number) => act(async () => new Promise((r) => setTimeout(r, ms)));
const open = async () => {
  await act(async () => root.render(<ListenPage />));
  await wait(0);
  await wait(0);
};
const button = (label: string) => [...container.querySelectorAll<HTMLButtonElement>("main button")].find((b) => b.getAttribute("aria-label") === label || b.textContent === label)!;
const press = async (label: string) => {
  await act(async () => button(label).click());
  await wait(330); // the player lets a choice rest for 300 ms
};
const title = () => container.querySelector("h2")?.textContent;
const player = () => players.at(-1)!;

describe("ListenPage", () => {
  it("shows a song right away, silent until play is pressed", async () => {
    await open();
    expect(title()).toBe("曲1");
    expect(container.querySelector(".why")?.textContent).toBe("NEW好きなアーティスト");
    expect(player().playing).toBe(false);
    await press("再生");
    expect(player()).toMatchObject({ uri: "spotify:track:s1", playing: true });
    await press("停止");
    expect(player().playing).toBe(false);
  });

  it("goes on by itself, and fetches more before the list runs out", async () => {
    await open();
    await press("再生");
    expect(next).toHaveBeenCalledTimes(1);
    await act(async () => player().report(false, 199_000));
    await act(async () => player().report(true, 0));
    await wait(330);
    expect(title()).toBe("曲2");
    expect(player()).toMatchObject({ uri: "spotify:track:s2", playing: true });
    await press("次へ");
    expect(next).toHaveBeenLastCalledWith(null, ["s1", "s2", "s3", "s4", "s5"]);
    expect(container.querySelectorAll(".crate li")).toHaveLength(10);
    expect(players).toHaveLength(1);
  });

  it("asks only once when nothing more is found", async () => {
    next.mockImplementation((_, seen) => Promise.resolve(reply({ songs: seen.length ? [] : songs(1, 2) })));
    await open();
    await press("次へ");
    expect(next).toHaveBeenCalledTimes(2);
    expect(button("次へ").disabled).toBe(true);
  });

  it("keeps a liked song playing; pressed again the heart is taken back", async () => {
    await open();
    await press("再生");
    await press("好き");
    expect(answerNext).toHaveBeenLastCalledWith("s1", "like");
    expect(title()).toBe("曲1");
    expect(button("好き").getAttribute("aria-pressed")).toBe("true");
    await press("好き");
    expect(answerNext).toHaveBeenLastCalledWith("s1", null);
    expect(button("好き").getAttribute("aria-pressed")).toBe("false");
  });

  it("moves on from a song that does not fit", async () => {
    await open();
    await press("好きではない");
    expect(answerNext).toHaveBeenLastCalledWith("s1", "dislike");
    expect(title()).toBe("曲2");
    expect(player().playing).toBe(false); // it was not playing before
  });

  it("puts the verdict back when it could not be saved", async () => {
    answerNext.mockRejectedValue(new Error("offline"));
    await open();
    await press("好き");
    expect(button("好き").getAttribute("aria-pressed")).toBe("false");
    expect(container.querySelector('[role="alert"]')).not.toBeNull();
  });

  it("switches stations and says what a hypothesis supposes", async () => {
    const stations = [{ id: "h1", label: "夜 + ピアノ", hypothesis: "静かな夜の曲が好き" }, { id: "t2", label: "夏", hypothesis: null }];
    next.mockImplementation((station) => Promise.resolve(reply({ stations, songs: station ? songs(20, 5) : songs(1, 5) })));
    await open();
    await press("夜 + ピアノ");
    expect(next).toHaveBeenLastCalledWith("h1", []);
    expect(title()).toBe("曲20");
    expect(container.querySelector(".why")?.textContent).toContain("静かな夜の曲が好き");
    expect(player().uri).toBe("spotify:track:s20");
  });

  it("offers one action and nothing else when there are no songs", async () => {
    next.mockResolvedValue(reply({ songs: [], spotify: "disconnected" }));
    await open();
    expect([...container.querySelectorAll("main a, main button")].map((e) => e.textContent)).toEqual(["Spotify から曲を取り込む"]);
  });

  it("shows an error when the songs cannot be loaded", async () => {
    next.mockRejectedValue(new Error("offline"));
    await open();
    expect(container.querySelector('[role="alert"]')).not.toBeNull();
    expect(container.querySelector(".booth")).toBeNull();
  });

  it("sends tags to Gemini only on request, then shows the new station", async () => {
    next.mockResolvedValue(reply({ gemini: true }));
    await open();
    await press("Gemini でチャンネルを増やす");
    expect(generate).not.toHaveBeenCalled();
    next.mockResolvedValue(reply({ gemini: true, stations: [{ id: "h1", label: "夜", hypothesis: "x" }] }));
    await press("送る");
    expect(generate).toHaveBeenCalledTimes(1);
    expect(button("夜")).toBeDefined();
    expect(title()).toBe("曲1");
  });

  it("cannot ask Gemini before there is enough to go on", async () => {
    needed = 2;
    next.mockResolvedValue(reply({ gemini: true }));
    await open();
    await press("Gemini でチャンネルを増やす");
    expect(container.querySelector(".ask")?.textContent).toBe("評価とタグ付けの済んだ曲が、あと2曲で使えます。");
  });
});
