// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api, type PicksReport, type TrackSummary } from "@/lib/api";
import GenreDiscovery from "./GenreDiscovery";
import PickList from "./PickList";

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const track = {
  id: 7,
  pseudonym: "T0007",
  title: "まだ聴いていない曲",
  artists: ["歌手A"],
  album: null,
  image_url: null,
  spotify_url: "https://open.spotify.com/track/abc",
  metadata_source: "spotify",
  origins: ["saved"],
  verdict: "unrated",
  score: null,
  comment: null,
  tags: [],
  tag_ids: [],
  tags_reviewed: false,
} as unknown as TrackSummary;

const report: PicksReport = {
  picks: [{ track, hypothesis: "哀愁のある曲を好きになりやすい", basis: "supported", match: "artist", reason: "歌手A のタグ付け済み3曲のうち3曲に #哀愁 が付いています" }],
  from_hypotheses: true,
  notes: [],
};

async function render(node: React.ReactNode) {
  const container = document.createElement("div");
  document.body.append(container);
  const root = createRoot(container);
  await act(async () => root.render(node));
  const button = (text: string) => [...container.querySelectorAll("button")].find((b) => b.textContent?.includes(text))!;
  return { container, button };
}

afterEach(() => {
  vi.restoreAllMocks();
  document.body.replaceChildren();
});

describe("PickList", () => {
  it("shows why a track was picked and rates it in place", async () => {
    const submit = vi.spyOn(api, "submitQueue").mockResolvedValue(track);
    const onRated = vi.fn().mockResolvedValue(undefined);
    const { container, button } = await render(<PickList report={report} tags={[]} onRated={onRated} />);

    expect(container.textContent).toContain("3曲のうち3曲に #哀愁");
    expect(container.querySelector("iframe")).toBeNull();

    await act(async () => button("まだ聴いていない曲").click());
    expect(container.querySelector("iframe")?.src).toBe("https://open.spotify.com/embed/track/abc");

    await act(async () => button("保存して選び直す").click());
    expect(submit).toHaveBeenCalledWith(7, { verdict: "like", score: null, comment: null }, []);
    expect(onRated).toHaveBeenCalledWith("まだ聴いていない曲");
    expect(container.querySelector("iframe")).toBeNull();
  });

  it("explains an empty list", async () => {
    const { container } = await render(<PickList report={{ picks: [], from_hypotheses: false, notes: ["評価待ちの曲がありません。"] }} tags={[]} onRated={vi.fn()} />);
    expect(container.textContent).toContain("評価待ちの曲がありません。");
  });
});

describe("GenreDiscovery", () => {
  it("searches only on request, hides known tracks and pages on", async () => {
    const item = (id: string, in_library: boolean) => ({ spotify_id: id, name: `曲${id}`, artists: ["x"], album: null, image_url: null, spotify_url: null, in_library });
    const search = vi.spyOn(api, "spotifySearch").mockResolvedValue({ total: 30, offset: 0, limit: 10, items: [item("1", false), item("2", true)], attribution: "" });
    const add = vi.spyOn(api, "spotifyAdd").mockResolvedValue({ created: 1, linked: 0, existing: 0, skipped: 0 });
    const onAdded = vi.fn().mockResolvedValue(undefined);
    const { container, button } = await render(<GenreDiscovery seeds={[{ genre: "shoegaze", hypothesis: "仮説" }]} onAdded={onAdded} />);

    expect(search).not.toHaveBeenCalled();
    await act(async () => button("shoegaze").click());
    expect(search).toHaveBeenCalledWith('genre:"shoegaze"', 0);
    expect(container.textContent).toContain("曲1");
    expect(container.textContent).not.toContain("曲2");

    await act(async () => button("評価待ちに追加").click());
    expect(add).toHaveBeenCalledWith("1");
    expect(onAdded).toHaveBeenCalled();
    expect(button("追加済み").disabled).toBe(true);

    await act(async () => button("ほかの曲を探す").click());
    expect(search).toHaveBeenLastCalledWith('genre:"shoegaze"', 10);
  });
});
