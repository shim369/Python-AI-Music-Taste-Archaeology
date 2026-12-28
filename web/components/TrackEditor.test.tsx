// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { TagSummary, TrackSummary } from "@/lib/api";
import TrackEditor from "./TrackEditor";

const track: TrackSummary = {
  id: 7,
  pseudonym: "T0007",
  title: "曲A",
  artists: ["歌手A"],
  album: null,
  image_url: null,
  spotify_url: null,
  metadata_source: "manual",
  origins: ["manual"],
  verdict: "unrated",
  score: null,
  comment: null,
  rated_at: null,
  tags: [],
  tag_ids: [],
  tags_reviewed: false,
  created_at: "2026-12-28T00:00:00Z",
};
const tags: TagSummary[] = [
  { id: 1, name: "夜に聴く", description: null, track_count: 0 },
  { id: 2, name: "明るい", description: null, track_count: 0 },
];

let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
});

function byText(selector: string, text: string): HTMLElement {
  const el = [...container.querySelectorAll<HTMLElement>(selector)].find((e) => e.textContent?.includes(text));
  if (!el) throw new Error(`no ${selector} with ${text}`);
  return el;
}

describe("TrackEditor", () => {
  it("in the queue, starts on 好き, hides 未評価 and always marks tags as reviewed", async () => {
    const onSubmit = vi.fn();
    await act(async () => root.render(<TrackEditor track={track} tags={tags} submitLabel="保存して次へ" forceReviewed onSubmit={onSubmit} />));

    expect(container.textContent).not.toContain("未評価");
    await act(async () => byText("label", "普通").querySelector("input")!.click());
    await act(async () => byText("label", "4").querySelector("input")!.click());
    await act(async () => byText("label", "明るい").querySelector("input")!.click());
    await act(async () => byText("button", "保存して次へ").click());

    expect(onSubmit).toHaveBeenCalledWith({
      rating: { verdict: "neutral", score: 4, comment: null },
      tagIds: [2],
      tagsReviewed: true,
    });
  });

  it("in the library, keeps the reviewed flag the user chose", async () => {
    const onSubmit = vi.fn();
    await act(async () => root.render(<TrackEditor track={{ ...track, verdict: "like", score: 5, tag_ids: [1] }} tags={tags} submitLabel="保存" onSubmit={onSubmit} />));

    await act(async () => byText("button", "保存").click());

    expect(onSubmit).toHaveBeenCalledWith({ rating: { verdict: "like", score: 5, comment: null }, tagIds: [1], tagsReviewed: false });
  });
});
