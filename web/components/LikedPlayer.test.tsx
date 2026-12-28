// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it, vi } from "vitest";

import type { TrackSummary } from "@/lib/api";
import LikedPlayer from "./LikedPlayer";

const track = (id: string) => ({ spotify_url: `https://open.spotify.com/track/${id}` }) as TrackSummary;

describe("LikedPlayer", () => {
  it("plays, stops and moves to another liked track", async () => {
    (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
    let update: (e: { data: { isPaused: boolean } }) => void = () => {};
    const controller = {
      addListener: vi.fn((_: string, listener: typeof update) => (update = listener)),
      loadUri: vi.fn(),
      resume: vi.fn(),
      pause: vi.fn(),
      destroy: vi.fn(),
    };
    const createController = vi.fn((_element, _options, callback) => callback(controller));
    const onPlayingChange = vi.fn();
    const container = document.createElement("div");
    const root = createRoot(container);
    const button = (text: string) => [...container.querySelectorAll("button")].find((b) => b.textContent?.includes(text))!;

    await act(async () => root.render(<LikedPlayer tracks={[track("aaa"), track("bbb")]} onPlayingChange={onPlayingChange} />));
    await act(async () => window.onSpotifyIframeApiReady!({ createController }));

    expect(button("停止").disabled).toBe(true);
    await act(async () => button("再生").click());
    expect(controller.resume).toHaveBeenCalledTimes(1);

    await act(async () => update({ data: { isPaused: false } }));
    expect(onPlayingChange).toHaveBeenLastCalledWith(true);
    await act(async () => button("停止").click());
    expect(controller.pause).toHaveBeenCalled();

    await act(async () => button("次の曲").click());
    expect(controller.loadUri).toHaveBeenCalledWith(expect.stringMatching(/^spotify:track:(aaa|bbb)$/));
    expect(controller.loadUri.mock.calls[0][0]).not.toBe(createController.mock.calls[0][1].uri);

    await act(async () => root.unmount());
    expect(controller.destroy).toHaveBeenCalled();
  });
});
