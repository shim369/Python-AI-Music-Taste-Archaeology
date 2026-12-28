// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const createPlaylist = vi.fn().mockResolvedValue({
  playlist: { id: "p2", name: "Mix", spotify_url: "https://open.spotify.com/playlist/p2" },
  added: 2,
  skipped: 0,
});
const list = vi.fn().mockResolvedValue({
  items: [{ id: "p1", name: "Existing", image_url: null, spotify_url: "https://open.spotify.com/playlist/p1", public: false }],
  offset: 0,
  total: 1,
  has_next: false,
});
const status = vi.fn().mockResolvedValue({ configured: true, connected: true, playlist_ready: true });

vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: {
    spotifyStatus: () => status(),
    tracks: () => Promise.resolve([{ score: 4 }, { score: 5 }, { score: 3 }]),
    spotifyPlaylists: (offset: number) => list(offset),
    createSpotifyPlaylist: (name: string, scores: number[], isPublic: boolean) => createPlaylist(name, scores, isPublic),
    logout: vi.fn(),
  },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }), usePathname: () => "/playlists" }));
vi.mock("next/link", () => ({ default: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

import PlaylistsPage from "./page";

let container: HTMLDivElement;
let root: Root;
const flush = () => act(async () => new Promise((resolve) => setTimeout(resolve, 0)));

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  createPlaylist.mockClear();
  list.mockClear();
  status.mockResolvedValue({ configured: true, connected: true, playlist_ready: true });
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

describe("PlaylistsPage", () => {
  it("creates a public playlist with multiple ratings and opens the player", async () => {
    await act(async () => root.render(<PlaylistsPage />));
    await flush();
    const checks = container.querySelectorAll<HTMLInputElement>('input[type="checkbox"]');
    await act(async () => { checks[3].click(); checks[4].click(); });
    expect(container.textContent).toContain("該当 2 曲");
    const name = container.querySelector<HTMLInputElement>('input[maxlength="100"]')!;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!.call(name, "Mix");
      name.dispatchEvent(new Event("input", { bubbles: true }));
      const select = container.querySelector("select")!;
      select.value = "public";
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await act(async () => container.querySelector("form")!.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })));
    await flush();
    expect(createPlaylist).toHaveBeenCalledWith("Mix", [4, 5], true);
    expect(container.textContent).toContain("2曲、除外 0曲");
    const open = [...container.querySelectorAll("button")].find((button) => button.textContent === "再生画面を開く")!;
    await act(async () => open.click());
    expect(container.querySelector("iframe")?.getAttribute("src")).toBe("https://open.spotify.com/embed/playlist/p1");
  });

  it("prompts existing connections to reauthorize without loading playlists", async () => {
    status.mockResolvedValue({ configured: true, connected: true, playlist_ready: false });
    await act(async () => root.render(<PlaylistsPage />));
    await flush();
    expect(container.textContent).toContain("再連携");
    expect(list).not.toHaveBeenCalled();
  });
});
