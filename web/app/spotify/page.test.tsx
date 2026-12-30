// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, statusMessage } from "@/lib/api";

const summary = { created: 3, linked: 0, existing: 1, skipped: 0, track_ids: [1, 2, 3, 4] };
const spotifyImport = vi.fn();

vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: {
    spotifyStatus: () => Promise.resolve({ configured: true, connected: true, playlist_ready: true, display_name: "shim", songs: 302, songs_named: 250, names_error: "Spotify API エラー（403）" }),
    disconnectPreview: () => Promise.resolve({ spotify_tracks: 0, linked_manual_tracks: 0 }),
    spotifyImport: (sources: string[], savedMax: number) => spotifyImport(sources, savedMax),
    logout: vi.fn(),
  },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }), usePathname: () => "/spotify" }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

import SpotifyPage from "./page";

let container: HTMLDivElement;
let root: Root;
const flush = () => act(async () => new Promise((resolve) => setTimeout(resolve, 0)));

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  spotifyImport.mockReset();
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

async function importSavedAndTopShort() {
  await act(async () => root.render(<SpotifyPage />));
  await flush();
  const section = [...container.querySelectorAll("section")].find((s) => s.textContent?.includes("ライブラリから取り込み"))!;
  const boxes = [...section.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
  await act(async () => boxes[1].click()); // よく聴く曲（直近4週間）; 保存済み is checked by default
  const form = section.querySelector("form")!;
  await act(async () => form.requestSubmit());
  await flush();
}

it("shows how many songs have a name today, and why the others do not", async () => {
  await act(async () => root.render(<SpotifyPage />));
  await flush();
  expect(container.textContent).toContain("いま読めている曲: 250 / 302曲");
  expect(container.querySelector('[role="alert"]')?.textContent).toBe("曲名を読めませんでした。Spotify API エラー（403）");
});

describe("Spotify library import", () => {
  it("imports one source per request", async () => {
    spotifyImport.mockImplementation(async (sources: string[]) => ({ results: [{ source: sources[0], summary }], error: null }));

    await importSavedAndTopShort();

    expect(spotifyImport.mock.calls.map(([sources]) => sources)).toEqual([["saved"], ["top_short"]]);
    expect(container.querySelectorAll("tbody tr")).toHaveLength(2);
  });

  it("keeps the finished sources and says what went wrong when a later one fails", async () => {
    spotifyImport
      .mockResolvedValueOnce({ results: [{ source: "saved", summary }], error: null })
      .mockRejectedValueOnce(new ApiError(statusMessage(504), 504));

    await importSavedAndTopShort();

    expect(container.querySelectorAll("tbody tr")).toHaveLength(1);
    expect(container.textContent).toContain("時間がかかりすぎて途中で止まりました");
    expect(container.textContent).toContain("ここまでの分は保存しました");
  });
});
