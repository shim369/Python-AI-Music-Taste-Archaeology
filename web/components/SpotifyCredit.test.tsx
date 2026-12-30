// @vitest-environment jsdom
import { readFileSync } from "node:fs";
import { join } from "node:path";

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

it("credits Spotify with its logo", async () => {
  await act(async () => root.render(<SpotifyCredit />));
  const link = container.querySelector("a")!;
  const logo = link.querySelector("img")!;
  expect(link.href).toBe("https://open.spotify.com/");
  expect([logo.getAttribute("src"), logo.alt]).toEqual([LOGO, "Spotify"]);

  // The space around the logo comes from the CSS, so the file must not bring its own.
  const svg = readFileSync(join(process.cwd(), "public", LOGO), "utf8");
  expect(svg).toContain(`width="${logo.width}" height="${logo.height}"`);
  expect(svg).not.toContain("<rect");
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
