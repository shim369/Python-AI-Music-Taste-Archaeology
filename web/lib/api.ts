// Types for the parts of the FastAPI responses this app reads (see docs/api.md).

export type Finding = "insufficient_data" | "higher" | "lower" | "no_practical_difference" | "unclear";

export interface RateEstimate {
  n: number;
  k: number;
  rate: number | null;
  ci_low: number | null;
  ci_high: number | null;
}

export interface MeanEstimate {
  n: number;
  mean: number | null;
}

export interface Comparison {
  n_a: number;
  n_b: number;
  diff: number | null;
  ci_low: number | null;
  ci_high: number | null;
  finding: Finding;
}

export interface GroupTendency {
  key: string;
  label: string;
  n_rated: number;
  like_rate: RateEstimate;
  sufficient: boolean;
}

export interface TagRelationship {
  tag_id: number;
  tag_name: string;
  with_tag: RateEstimate;
  without_tag: RateEstimate;
  like_rate_comparison: Comparison;
}

export interface MonthlyTaste {
  month: string;
  n_like: number;
  n_neutral: number;
  n_dislike: number;
  like_rate: RateEstimate;
  mean_score: MeanEstimate;
  track_ids: number[];
}

export interface TasteReport {
  generated_at: string;
  thresholds: { min_group_size: number; confidence_level: number; drift_window_size: number };
  data_quality: { n_tracks: number; n_rated: number; n_unrated: number };
  distribution: { like_rate: RateEstimate };
  artists: GroupTendency[];
  tags: TagRelationship[];
  drift: { window_size: number; first_vs_last: Comparison | null };
  monthly: MonthlyTaste[];
}

export class UnauthorizedError extends Error {}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...init,
    headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}), ...init?.headers },
  });
  if (response.status === 401 && !path.startsWith("/api/auth/login")) throw new UnauthorizedError();
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown };
    const detail = typeof body.detail === "string" ? body.detail : "サーバーに接続できませんでした。";
    throw new ApiError(detail, response.status);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  login: (username: string, password: string) =>
    request<void>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
  analysis: () => request<TasteReport>("/api/analysis"),
};
