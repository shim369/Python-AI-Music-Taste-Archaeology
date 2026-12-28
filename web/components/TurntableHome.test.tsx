// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Track } from "@/lib/tracklist";
import TurntableHome from "./TurntableHome";

vi.mock("next/dynamic", () => ({ default: () => () => <div data-testid="turntable" /> }));

const tracks: Track[] = [
  { no: "A1", side: "A", title: "好き率", value: "54%", detail: ["評価した56曲のうち30曲が「好き」"] },
  { no: "A2", side: "A", title: "評価待ち", value: "64曲", detail: ["まだ評価していない曲", "評価すると分析が増えます"] },
  { no: "B1", side: "B", title: "歌手A", value: "83%", detail: ["評価した6曲の好き率"], fromSpotify: true },
];

function setReducedMotion(reduced: boolean) {
  window.matchMedia = vi.fn().mockImplementation((query: string) => ({
    matches: reduced && query.includes("reduce"),
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
}

let container: HTMLDivElement;

beforeEach(() => {
  // jsdom has no WebGL; the page then shows the track list alone.
  HTMLCanvasElement.prototype.getContext = vi.fn().mockReturnValue(null) as never;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
});

afterEach(() => container.remove());

async function render() {
  const root = createRoot(container);
  await act(async () => root.render(<TurntableHome tracks={tracks} liked={[]} />));
  return root;
}

describe("TurntableHome", () => {
  it("lists both sides and waits for the scroll before showing a result", async () => {
    setReducedMotion(false);
    const root = await render();

    expect([...container.querySelectorAll("h2")].map((h) => h.textContent)).toEqual(["SIDE A", "SIDE B"]);
    expect(container.querySelectorAll("button.track")).toHaveLength(3);
    expect(container.textContent).toContain("スクロールして針を落とす");
    expect((container.querySelector("section") as HTMLElement).style.height).toBe("460vh");
    await act(async () => root.unmount());
  });

  it("keeps the track list and selection without showing the boxed explanation", async () => {
    setReducedMotion(true);
    const root = await render();

    const buttons = container.querySelectorAll<HTMLButtonElement>("button.track");
    expect(buttons[0].getAttribute("aria-current")).toBe("true");
    expect(buttons[1].textContent).toContain("評価待ち");
    await act(async () => buttons[1].click());
    expect(buttons[1].getAttribute("aria-current")).toBe("true");
    expect(container.querySelector(".note-card")).toBeNull();
    expect(container.textContent).not.toContain("まだ評価していない曲");
    expect(container.textContent).not.toContain("評価すると分析が増えます");
    await act(async () => (container.querySelectorAll("button.track")[2] as HTMLButtonElement).click());
    expect(buttons[2].getAttribute("aria-current")).toBe("true");
    expect(buttons[2].textContent).toContain("歌手A");
    expect((container.querySelector("section") as HTMLElement).style.height).toBe("");
    await act(async () => root.unmount());
  });
});
