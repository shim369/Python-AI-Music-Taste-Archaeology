// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, expect, it } from "vitest";

import SpotifyCredit, { LOGO } from "./SpotifyCredit";
import SpotifyLink from "./SpotifyLink";

let container: HTMLElement;
let root: Root;
beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  root = createRoot(container);
});
afterEach(async () => act(async () => root.unmount()));

it("credits Spotify with its logo, and with its name while the logo file is missing", async () => {
  Object.defineProperty(HTMLImageElement.prototype, "complete", { configurable: true, get: () => false });
  await act(async () => root.render(<SpotifyCredit />));
  const link = container.querySelector("a")!;
  const logo = link.querySelector("img")!;
  expect(link.href).toBe("https://open.spotify.com/");
  expect([logo.getAttribute("src"), logo.alt]).toEqual([LOGO, "Spotify"]);

  await act(async () => logo.dispatchEvent(new Event("error")));
  expect(link.querySelector("img")).toBeNull();
  expect(link.textContent).toBe("楽曲情報・ジャケット画像の提供元: Spotify");
});

it("links a song to Spotify, and nothing that is not there", async () => {
  await act(async () => root.render(<SpotifyLink url="https://open.spotify.com/track/abc" title="夜の曲" />));
  const link = container.querySelector("a")!;
  expect(link.href).toBe("https://open.spotify.com/track/abc");
  expect(link.getAttribute("aria-label")).toBe("「夜の曲」をSpotifyで開く");

  for (const url of [null, "", "javascript:alert(1)", "https://open.spotify.com.example/track/abc"]) {
    await act(async () => root.render(<SpotifyLink url={url} title="夜の曲" />));
    expect(container.querySelector("a")).toBeNull();
  }
});
