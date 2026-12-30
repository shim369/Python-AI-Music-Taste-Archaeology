// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MonthDetail, MonthlyTaste, StrataState } from "@/lib/api";
import type { PlaybackUpdate } from "@/lib/spotifyEmbed";

const rate = (k: number, n: number) => ({ n, k, rate: n ? k / n : null, ci_low: n ? 0.3 : null, ci_high: n ? 0.8 : null });
const month = (m: string, k: number, n: number, ids: number[]): MonthlyTaste => ({
  month: m,
  n_like: k,
  n_neutral: n - k,
  n_dislike: 0,
  like_rate: rate(k, n),
  mean_score: { n: 0, mean: null },
  track_ids: ids,
});

const ids = (from: number, n: number) => Array.from({ length: n }, (_, i) => from + i);
const months = [
  month("2025-10", 2, 2, [1, 2]),
  month("2025-11", 1, 1, [3]),
  month("2025-12", 0, 0, []),
  month("2026-10", 2, 4, [4, 5, 6, 7]),
  month("2026-11", 0, 0, []),
  month("2026-12", 9, 19, ids(8, 19)),
];
let listed = months;
const offSpotify = new Set([5, 24]);
const detail = (m: MonthlyTaste): MonthDetail => ({
  summary: m,
  tracks: m.track_ids.map((id) => ({
    verdict_then: "like",
    track: { id, pseudonym: `T${id}`, title: `曲${id}`, artists: ["歌手"], album: null, image_url: null, spotify_url: offSpotify.has(id) ? null : `https://open.spotify.com/track/s${id}`, metadata_source: "manual", origins: ["manual"], verdict: id === 5 ? "dislike" : "like", score: null, comment: null, rated_at: null, tags: [], tag_ids: [], tags_reviewed: false, created_at: "" },
  })),
});

const layer = (start: string, end: string, name: string) => ({ start, end, name, description: `${name}の説明`, tags: ["静か"] });
const noStrata: StrataState = { gemini_enabled: false, ready: false, strata: [] };
let strata = noStrata;
const nameStrata = vi.fn(() => Promise.resolve(strata));
const monthApi = vi.fn((m: string) => Promise.resolve(detail(months.find((x) => x.month === m)!)));
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: { months: () => Promise.resolve(listed), month: (m: string) => monthApi(m), strata: () => Promise.resolve(strata), nameStrata: () => nameStrata(), logout: vi.fn() },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }), usePathname: () => "/months" }));
vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="jukebox" /> }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

// Stands in for Spotify's player: keeps what it was told and reports back like the real one.
class Player {
  playing = false;
  gone = false;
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
    this.gone = true;
    this.playing = false;
  }
}
const players: Player[] = [];
let blocked = false;
vi.mock("@/lib/spotifyEmbed", () => ({
  loadIframeApi: () =>
    blocked
      ? Promise.reject(new Error("blocked"))
      : Promise.resolve({
          createController(_: HTMLElement, { uri }: { uri: string }, done: (player: Player) => void) {
            players.push(new Player(uri));
            done(players.at(-1)!);
          },
        }),
}));

import MonthsPage from "./page";

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  window.matchMedia = vi.fn().mockReturnValue({ matches: true, addEventListener: vi.fn(), removeEventListener: vi.fn() });
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as never;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  monthApi.mockClear();
  Object.defineProperty(navigator, "userActivation", { value: { hasBeenActive: true }, configurable: true }); // a card was pressed
  listed = months;
  strata = noStrata;
  blocked = false;
  players.length = 0;
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

const flush = () => act(async () => new Promise((r) => setTimeout(r, 0)));

const open = async () => {
  await act(async () => root.render(<MonthsPage />));
  await flush();
  await flush();
};
const press = async (label: string) => {
  await act(async () => container.querySelector<HTMLButtonElement>(`[aria-label="${label}"]`)!.click());
  await flush();
};
const heading = () => container.querySelector("h2")?.textContent;
const titles = () => [...container.querySelectorAll(".card .name")].map((e) => e.textContent);
const pressed = () => [...container.querySelectorAll('.key[aria-pressed="true"]')].map((e) => e.textContent);

describe("MonthsPage", () => {
  it("opens the latest rated month, with names and artists and nothing else on the cards", async () => {
    await open();
    expect(monthApi).toHaveBeenCalledWith("2026-12");
    expect(heading()).toBe("2026年12月の曲目 19曲");
    expect(pressed()).toEqual(["12"]);
    expect(titles()).toHaveLength(8);
    expect(container.querySelector(".card")?.textContent).toBe("1曲8歌手");
    expect(container.textContent).not.toMatch(/好き|%|★/);
  });

  it("shows the layer of taste that the chosen month belongs to", async () => {
    strata = { gemini_enabled: true, ready: true, strata: [layer("2026-09", "2026-10", "静けさの秋")] };
    const note = () => container.querySelector(".stratum")?.textContent;
    await open();
    expect(note()).toContain("この月の地層には、まだ名前がありません。");
    await press("10月");
    expect(note()).toContain("2026年9月〜2026年10月の地層静けさの秋静けさの秋の説明#静か");

    expect(nameStrata).not.toHaveBeenCalled();
    nameStrata.mockResolvedValue({ ...strata, strata: [layer("2026-10", "2026-12", "轟音の冬")] });
    await act(async () => container.querySelector<HTMLButtonElement>(".stratum button")!.click());
    expect(note()).toContain("轟音の冬");
  });

  it("says nothing about layers without Gemini, and what is missing with too few months", async () => {
    await open();
    expect(container.querySelector(".stratum")).toBeNull();
    await act(async () => root.unmount());
    root = createRoot(container);
    strata = { ...noStrata, gemini_enabled: true };
    await open();
    expect(container.querySelector(".stratum")?.textContent).toContain("2か月たまると");
    expect(container.querySelector(".stratum button")).toBeNull();
  });

  it("has twelve keys; only months with a record can be pressed", async () => {
    await open();
    const keys = [...container.querySelectorAll<HTMLButtonElement>(".key")];
    expect(keys.map((k) => k.textContent)).toEqual(ids(1, 12).map(String));
    expect(keys.filter((k) => !k.disabled).map((k) => k.textContent)).toEqual(["10", "12"]);

    await press("10月");
    expect(monthApi).toHaveBeenLastCalledWith("2026-10");
    expect(titles()).toEqual(["曲4", "曲5", "曲6", "曲7"]);
    expect(pressed()).toEqual(["10"]);
  });

  it("turns the cards for more than eight songs and starts at the first ones in another month", async () => {
    await open();
    const next = () => container.querySelector<HTMLButtonElement>('[aria-label="次の曲目"]');
    await press("次の曲目");
    await press("次の曲目");
    expect(titles()).toEqual(["曲24", "曲25", "曲26"]);
    expect(container.querySelector(".card .no")?.textContent).toBe("17");
    expect(next()?.disabled).toBe(true);

    await press("10月");
    expect(next()).toBeNull();
    await press("12月");
    expect(titles()[0]).toBe("曲8");
  });

  it("switches the year only when there are several, and keeps the month or takes the last one", async () => {
    await open();
    expect(container.querySelector(".cabinet-year")?.textContent).toBe("2026");
    await press("前の年");
    expect(monthApi).toHaveBeenLastCalledWith("2025-11"); // no record in 2025-12
    expect(container.querySelector(".cabinet-year")?.textContent).toBe("2025");
    expect(container.querySelector<HTMLButtonElement>('[aria-label="前の年"]')?.disabled).toBe(true);
    await press("10月");
    await press("次の年");
    expect(monthApi).toHaveBeenLastCalledWith("2026-10");
  });

  it("shows no year switch for one year", async () => {
    listed = months.slice(-1);
    await open();
    expect(container.querySelector(".cabinet-year")).toBeNull();
    expect(pressed()).toEqual(["12"]);
  });

  it("says so when nothing is rated yet, and asks for nothing", async () => {
    listed = [];
    await open();
    expect(container.textContent).toContain("まだ評価がありません。");
    expect(monthApi).not.toHaveBeenCalled();
  });

  it("lets the same key try again after an error", async () => {
    monthApi.mockImplementationOnce(() => Promise.reject(new Error("offline")));
    await open();
    expect(container.querySelector('[role="alert"]')?.textContent).toBe("この月の曲目を読み込めませんでした。");
    await press("12月");
    expect(titles()).toHaveLength(8);
  });

  describe("playing", () => {
    const player = () => players.at(-1)!;
    const card = (title: string) => [...container.querySelectorAll<HTMLElement>(".card")].find((c) => c.querySelector(".name")?.textContent === title)!;
    const settle = () => act(async () => new Promise((r) => setTimeout(r, 330))); // the hook lets a choice rest for 300 ms
    const tap = async (title: string) => {
      await act(async () => card(title).click());
      await settle();
    };
    const finish = async () => {
      await act(async () => player().report(false, 199_000));
      await act(async () => player().report(true, 0));
      await settle();
    };

    it("plays the pressed song on this page; pressed again it pauses, and goes on", async () => {
      await open();
      expect(container.querySelector("a.card")).toBeNull();
      expect(player().playing).toBe(false); // nothing plays by itself
      await tap("曲10");
      expect(player()).toMatchObject({ uri: "spotify:track:s10", playing: true });
      expect(card("曲10").className).toBe("card on sounding");
      expect(container.querySelector('[role="status"]')?.textContent).toBe("曲10 を再生中");

      await tap("曲10");
      expect(player().playing).toBe(false);
      expect(card("曲10").className).toBe("card paused");
      await tap("曲10");
      expect(player()).toMatchObject({ uri: "spotify:track:s10", playing: true });

      await tap("曲12");
      expect(player()).toMatchObject({ uri: "spotify:track:s12", playing: true });
      expect(container.querySelectorAll(".card.on")).toHaveLength(1);
      expect(players).toHaveLength(1); // one player for the whole month
    });

    it("goes on to the next song and turns the cards with it", async () => {
      await open();
      await tap("曲15"); // the eighth card
      await finish();
      expect(player()).toMatchObject({ uri: "spotify:track:s16", playing: true });
      expect(card("曲16").className).toBe("card on sounding");
      expect(titles()[0]).toBe("曲16");
    });

    it("leaves the cards alone while another page is being read", async () => {
      await open();
      await tap("曲8");
      await press("次の曲目");
      await finish();
      expect(player().uri).toBe("spotify:track:s9");
      expect(titles()[0]).toBe("曲16");
    });

    it("cannot press songs that are not on Spotify, skips them, and stops after the last", async () => {
      await open();
      await press("次の曲目");
      await press("次の曲目");
      expect(card("曲24").tagName).toBe("SPAN");
      expect(card("曲24").className).toBe("card mute");
      await press("前の曲目");
      await tap("曲23");
      await finish();
      expect(player()).toMatchObject({ uri: "spotify:track:s25", playing: true });
      await finish();
      expect(player()).toMatchObject({ uri: "spotify:track:s26", playing: true });
      await finish();
      expect(player().playing).toBe(false);
      expect(card("曲26").className).toBe("card paused");
      await tap("曲26");
      expect(player().playing).toBe(true);
    });

    it("stops when the month changes; the new month waits for a press", async () => {
      await open();
      await tap("曲8");
      const before = player();
      await press("10月");
      await settle();
      expect(before).toMatchObject({ gone: true, playing: false });
      expect(player()).toMatchObject({ uri: "spotify:track:s4", playing: false });
      expect(container.querySelector(".card.on, .card.paused")).toBeNull();
      await tap("曲4");
      expect(player().playing).toBe(true);
    });

    it("marks the card when play is pressed inside Spotify's player", async () => {
      await open();
      await act(async () => new Promise((r) => setTimeout(r, 1600)));
      await act(async () => player().report(false));
      expect(card("曲8").className).toBe("card on sounding");
    });

    it("leads to Spotify when its player cannot be loaded", async () => {
      blocked = true;
      await open();
      expect(card("曲8").getAttribute("href")).toBe("https://open.spotify.com/track/s8");
      expect(container.querySelector(".cabinet-player")?.className).toContain("off");
    });
  });
});
