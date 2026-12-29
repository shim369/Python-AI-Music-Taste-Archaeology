// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, type TagSummary, type TrackSummary } from "@/lib/api";
import TrackEditor from "./TrackEditor";

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));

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
  vi.spyOn(api, "tagSuggestionState").mockResolvedValue({ gemini_enabled: true });
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  container = document.createElement("div");
  document.body.append(container);
  root = createRoot(container);
});

afterEach(async () => {
  await act(async () => root.unmount());
  container.remove();
  vi.restoreAllMocks();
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

  it("offers tags from the comment and attaches only the ones that are picked", async () => {
    const onSubmit = vi.fn();
    const onTagCreated = vi.fn();
    const suggest = vi.spyOn(api, "suggestTags").mockResolvedValue({ known: [1], new: ["声が近い", "静か"] });
    const create = vi.spyOn(api, "createTag").mockResolvedValue({ id: 3, name: "声が近い", description: null, track_count: 0 });
    await act(async () => root.render(<TrackEditor track={{ ...track, comment: "夜、声が近い" }} tags={tags} submitLabel="保存" forceReviewed onSubmit={onSubmit} onTagCreated={onTagCreated} />));

    await act(async () => byText("button", "タグ案を出す").click());
    expect(suggest).toHaveBeenCalledWith(7, "夜、声が近い");
    expect(create).not.toHaveBeenCalled();
    await act(async () => byText("button", "+ 夜に聴く").click());
    await act(async () => byText("button", "+ 声が近い").click());

    expect(create).toHaveBeenCalledExactlyOnceWith("声が近い", null);
    expect(onTagCreated).toHaveBeenCalledOnce();
    expect([...container.querySelectorAll(".suggested")].map((e) => e.textContent)).toEqual(["+ 静か新しいタグ"]);
    await act(async () => byText("button", "保存").click());
    expect(onSubmit.mock.calls[0][0].tagIds).toEqual([1, 3]);
  });

  it("asks nothing without a comment and shows why a comment was not sent", async () => {
    vi.spyOn(api, "suggestTags").mockRejectedValue(new ApiError("曲名は送りません。", 422));
    await act(async () => root.render(<TrackEditor track={track} tags={tags} submitLabel="保存" onSubmit={vi.fn()} />));
    expect((byText("button", "タグ案を出す") as HTMLButtonElement).disabled).toBe(true);

    await act(async () => root.render(<TrackEditor key="b" track={{ ...track, comment: "曲A" }} tags={tags} submitLabel="保存" onSubmit={vi.fn()} />));
    await act(async () => byText("button", "タグ案を出す").click());
    expect(container.querySelector("[role=alert]")?.textContent).toBe("曲名は送りません。");
  });

  it("has no suggestions when Gemini is not set up", async () => {
    vi.spyOn(api, "tagSuggestionState").mockResolvedValue({ gemini_enabled: false });
    await act(async () => root.render(<TrackEditor track={track} tags={tags} submitLabel="保存" onSubmit={vi.fn()} />));
    expect(container.textContent).not.toContain("タグ案");
  });
});
