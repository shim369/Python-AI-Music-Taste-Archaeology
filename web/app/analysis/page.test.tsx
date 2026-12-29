// @vitest-environment jsdom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { expect, it, vi } from "vitest";

import type { Comparison, Finding, HypothesesState, Hypothesis, TasteReport } from "@/lib/api";

const rate = (k: number, n: number) => ({ n, k, rate: k / n, ci_low: 0.3, ci_high: 0.8 });
const compared = (finding: Finding): Comparison => ({ n_a: 6, n_b: 9, diff: 0.2, ci_low: 0.1, ci_high: 0.3, finding });
const tag = (id: number, name: string, finding: Finding) => ({ tag_id: id, tag_name: name, with_tag: rate(5, 6), without_tag: rate(3, 9), like_rate_comparison: compared(finding) });
const artist = (key: string, n_like: number, n_rated: number) => ({ key, label: `歌手${key}`, n_rated, n_like, like_rate: rate(n_like, n_rated), sufficient: true });

const report: TasteReport = {
  generated_at: "",
  thresholds: { min_group_size: 5, confidence_level: 0.95, drift_window_size: 10 },
  data_quality: { n_tracks: 20, n_rated: 15, n_unrated: 5 },
  distribution: { like_rate: rate(8, 15), counts: [{ verdict: "like", count: 8, share_of_rated: 8 / 15 }, { verdict: "unrated", count: 5, share_of_rated: null }] },
  artists: [artist("A", 2, 9), artist("B", 5, 5), artist("C", 0, 3)],
  tags: [tag(1, "朝", "unclear"), tag(2, "夜", "higher")],
  drift: { window_size: 10, first_vs_last: compared("higher") },
  monthly: [],
};
const hypothesis = (id: number, over: Partial<Hypothesis> = {}): Hypothesis => ({
  id,
  title: `仮説${id}`,
  description: "説明",
  uncertainty: null,
  created_at: "",
  tags: ["夜"],
  metric: "like_rate",
  direction: "higher",
  genres: [],
  judgement: { verdict: "supported", comparison: compared("higher"), value_with: 1, value_without: 0 },
  revised_from: null,
  ...over,
});
const state = (...list: Hypothesis[]): HypothesesState => ({ gemini_enabled: true, preview: { needed: 0, built: { payload: { tags: [] }, withheld_tags: [] } }, hypotheses: list });
const hypotheses = vi.fn(() => Promise.resolve(state()));
const revise = vi.fn(() => Promise.resolve({ created: 1, known: 0, dropped: 0, refuted: 0 })) as unknown as ReturnType<typeof vi.fn<(id: number) => Promise<unknown>>>;
vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  api: { analysis: () => Promise.resolve(report), hypotheses: () => hypotheses(), reviseHypothesis: (id: number) => revise(id) },
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }), usePathname: () => "/analysis" }));

import AnalysisPage from "./page";

it("tells tags and artists apart in words and song counts, never as a like rate", async () => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const container = document.createElement("div");
  const root = createRoot(container);
  await act(async () => root.render(<AnalysisPage />));
  await act(async () => new Promise((r) => setTimeout(r, 0)));

  expect([...container.querySelectorAll(".findings li")].map((li) => li.textContent)).toEqual(["夜好きになりやすい", "朝まだわからない", "歌手B5曲", "歌手A2曲"]);
  expect(container.textContent).not.toMatch(/好き率|%|pt/);
  await act(async () => root.unmount());
});

it("offers to replace a refuted hypothesis and then shows what it became", async () => {
  hypotheses.mockResolvedValue(state(hypothesis(1), hypothesis(2, { judgement: { verdict: "not_supported", comparison: compared("lower"), value_with: 0, value_without: 1 } })));
  const container = document.createElement("div");
  const root = createRoot(container);
  await act(async () => root.render(<AnalysisPage />));
  await act(async () => new Promise((r) => setTimeout(r, 0)));
  const review = () => container.querySelector('[aria-label="仮説の見直し"]')!;
  expect(review().textContent).toContain("仮説2評価してみると、逆でした。");
  expect(review().textContent).not.toContain("仮説1");

  hypotheses.mockResolvedValue(state(hypothesis(3, { revised_from: "仮説2" })));
  const button = [...review().querySelectorAll("button")].find((b) => b.textContent === "立て直す")!;
  await act(async () => button.click());

  expect(revise).toHaveBeenCalledExactlyOnceWith(2);
  expect(review().textContent).toContain("仮説2 から立て直し仮説3");
  expect(review().textContent).toContain("いまの評価と合っています。");
  await act(async () => root.unmount());
});
