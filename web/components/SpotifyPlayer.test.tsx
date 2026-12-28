// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";

import SpotifyPlayer from "./SpotifyPlayer";

async function render(url: string | null) {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  await act(async () => root.render(<SpotifyPlayer url={url} title="曲A" />));
  const src = container.querySelector("iframe")?.getAttribute("src") ?? null;
  await act(async () => root.unmount());
  return src;
}

describe("SpotifyPlayer", () => {
  it("embeds the track from its Spotify URL", async () => {
    expect(await render("https://open.spotify.com/track/abc123?si=x")).toBe("https://open.spotify.com/embed/track/abc123");
  });

  it("shows nothing without a Spotify track URL", async () => {
    expect(await render(null)).toBeNull();
    expect(await render("https://example.com/track/abc123")).toBeNull();
  });
});
