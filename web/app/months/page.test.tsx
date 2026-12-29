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

const months = [month("2026-10", 2, 4, [1, 2, 3, 4]), month("2026-11", 0, 0, []), month("2026-12", 3, 3, [5, 6, 7])];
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
  api: { months: () => Promise.resolve(months), month: (m: string) => monthApi(m), logout: vi.fn() },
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
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

const flush = () => act(async () => new Promise((r) => setTimeout(r, 0)));

describe("MonthsPage", () => {
  it("opens the latest rated month and shows the verdict counted then", async () => {
    await act(async () => root.render(<MonthsPage />));
    await flush();
    await flush();

    expect(monthApi).toHaveBeenCalledWith("2026-12");
    expect(container.querySelector("h2")?.textContent).toBe("2026年12月の曲目3曲");
    expect(container.textContent).not.toMatch(/好き率|%/);
    const rows = [...container.querySelectorAll(".tracklist li")].map((li) => li.textContent);
    expect(rows).toHaveLength(3);
    expect(rows[0]).toContain("曲5");
    expect(rows[0]).toContain("（今は好きではない）");
  });

  it("switches months from the picker; empty months load nothing", async () => {
    await act(async () => root.render(<MonthsPage />));
    await flush();
    const options = [...container.querySelectorAll<HTMLButtonElement>(".month")];
    expect(options.map((o) => o.getAttribute("aria-selected"))).toEqual(["false", "false", "true"]);

    monthApi.mockClear();
    await act(async () => options[1].click());
    await flush();
    expect(monthApi).not.toHaveBeenCalled();
    expect(container.textContent).toContain("この月に初めて評価した曲はありません");

    await act(async () => options[0].click());
    await flush();
    expect(monthApi).toHaveBeenCalledWith("2026-10");
    expect(container.querySelectorAll(".tracklist li")).toHaveLength(4);
  });
});
