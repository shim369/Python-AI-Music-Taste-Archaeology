// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const logout = vi.fn().mockResolvedValue(undefined);
const replace = vi.fn();

vi.mock("@/lib/api", () => ({ api: { logout: () => logout() } }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }), usePathname: () => "/playlists" }));
vi.mock("next/link", () => ({
  default: ({ children, href, onClick, ...props }: React.ComponentProps<"a">) => <a href={href} onClick={onClick} {...props}>{children}</a>,
}));

import Header from "./Header";

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
  logout.mockClear();
  replace.mockClear();
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

describe("Header menu", () => {
  it("toggles the navigation, marks the current page and closes on selection", async () => {
    await act(async () => root.render(<Header />));
    const toggle = container.querySelector<HTMLButtonElement>(".menu-toggle")!;
    const nav = container.querySelector("nav")!;
    expect(nav.hidden).toBe(true);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await act(async () => toggle.click());
    expect(nav.hidden).toBe(false);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(nav.querySelector('a[aria-current="page"]')?.textContent).toBe("Playlists");
    expect([...nav.querySelectorAll("a")].map((link) => link.textContent)).toEqual([
      "Home", "Jukebox", "評価", "次に聴く曲", "Library", "Tags", "Analysis", "Playlists", "Spotify",
    ]);
    nav.addEventListener("click", (event) => event.preventDefault(), { once: true });
    await act(async () => nav.querySelector<HTMLAnchorElement>('a[href="/playlists"]')!.click());
    expect(nav.hidden).toBe(true);
  });

  it("closes on Escape or an outside click, and logs out from the menu", async () => {
    await act(async () => root.render(<Header />));
    const toggle = container.querySelector<HTMLButtonElement>(".menu-toggle")!;
    const nav = container.querySelector("nav")!;
    await act(async () => toggle.click());
    await act(async () => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true })));
    expect(nav.hidden).toBe(true);
    expect(document.activeElement).toBe(toggle);
    await act(async () => toggle.click());
    await act(async () => document.body.dispatchEvent(new Event("pointerdown", { bubbles: true })));
    expect(nav.hidden).toBe(true);
    await act(async () => toggle.click());
    await act(async () => nav.querySelector<HTMLButtonElement>("button")!.click());
    expect(logout).toHaveBeenCalledOnce();
    expect(replace).toHaveBeenCalledWith("/login");
    expect(nav.hidden).toBe(true);
  });
});
