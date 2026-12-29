// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MonthDetail, MonthlyTaste } from "@/lib/api";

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
const detail = (m: MonthlyTaste): MonthDetail => ({
  summary: m,
  tracks: m.track_ids.map((id) => ({
    verdict_then: "like",
    track: { id, pseudonym: `T${id}`, title: `曲${id}`, artists: ["歌手"], album: null, image_url: null, spotify_url: null, metadata_source: "manual", origins: ["manual"], verdict: id === 5 ? "dislike" : "like", score: null, comment: null, rated_at: null, tags: [], tag_ids: [], tags_reviewed: false, created_at: "" },
  })),
});

const monthApi = vi.fn((m: string) => Promise.resolve(detail(months.find((x) => x.month === m)!)));
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: { months: () => Promise.resolve(listed), month: (m: string) => monthApi(m), logout: vi.fn() },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }), usePathname: () => "/months" }));
vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="jukebox" /> }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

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
  listed = months;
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
});
