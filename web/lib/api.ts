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
  needed_a?: number;
  needed_b?: number;
}

export interface GroupTendency {
  key: string;
  label: string;
  n_rated: number;
  n_like?: number;
  n_neutral?: number;
  n_dislike?: number;
  like_rate: RateEstimate;
  mean_score?: MeanEstimate;
  sufficient: boolean;
  needed?: number;
}

export interface TagRelationship {
  tag_id: number;
  tag_name: string;
  with_tag: RateEstimate;
  without_tag: RateEstimate;
  like_rate_comparison: Comparison;
  score_with?: MeanEstimate;
  score_without?: MeanEstimate;
  n_excluded_unreviewed?: number;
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

export type Verdict = "like" | "neutral" | "dislike" | "unrated";
export type Origin = "search" | "saved" | "top_short" | "top_medium" | "top_long" | "recent" | "manual";

export interface TrackSummary {
  id: number;
  pseudonym: string;
  title: string;
  artists: string[];
  album: string | null;
  image_url: string | null;
  spotify_url: string | null;
  metadata_source: "manual" | "spotify";
  origins: Origin[];
  verdict: Verdict;
  score: number | null;
  comment: string | null;
  rated_at: string | null;
  tags: string[];
  tag_ids: number[];
  tags_reviewed: boolean;
  created_at: string;
}

export interface TagSummary {
  id: number;
  name: string;
  description: string | null;
  track_count: number;
}

export interface RatingInput {
  verdict: Verdict;
  score: number | null;
  comment: string | null;
}

export interface QueueState {
  size: number;
  next: TrackSummary | null;
}

export interface MonthDetail {
  summary: MonthlyTaste;
  tracks: { track: TrackSummary; verdict_then: Verdict }[];
}

export interface SpotifyStatus {
  configured: boolean;
  connected: boolean;
  display_name: string | null;
  playlist_ready: boolean;
  attribution: string;
}

export interface Playlist {
  id: string;
  name: string;
  image_url: string | null;
  spotify_url: string;
  public: boolean | null;
}

export interface PlaylistPage {
  items: Playlist[];
  offset: number;
  total: number;
  has_next: boolean;
}

export interface PlaylistCreated {
  playlist: Playlist;
  added: number;
  skipped: number;
}

export interface SearchItem {
  spotify_id: string;
  name: string;
  artists: string[];
  album: string | null;
  image_url: string | null;
  spotify_url: string | null;
  in_library: boolean;
}

export interface SearchResult {
  total: number;
  offset: number;
  limit: number;
  items: SearchItem[];
  attribution: string;
}

export interface ImportSummary {
  created: number;
  linked: number;
  existing: number;
  skipped: number;
}

export interface ImportResult {
  results: { source: Origin; summary: ImportSummary }[];
  error: { code: string; detail: string } | null;
}

export interface DisconnectPreview {
  spotify_tracks: number;
  linked_manual_tracks: number;
}

export interface TrackFilterParams {
  q?: string;
  verdict?: Verdict[];
  tag_id?: number[];
  origin?: Origin;
  tags_unreviewed?: boolean;
}

export interface TasteReport {
  generated_at: string;
  thresholds: { min_group_size: number; confidence_level: number; drift_window_size: number };
  data_quality: {
    n_tracks: number;
    n_rated: number;
    n_unrated: number;
    n_scored?: number;
    n_tags_reviewed?: number;
    n_tags?: number;
    notes?: string[];
  };
  distribution: {
    like_rate: RateEstimate;
    counts?: { verdict: Verdict; count: number; share_of_rated: number | null }[];
    mean_score?: MeanEstimate;
  };
  artists: GroupTendency[];
  tags: TagRelationship[];
  drift: {
    window_size: number;
    first_vs_last: Comparison | null;
    windows?: { index: number; start: string; end: string; like_rate: RateEstimate }[];
    n_tracks_rerated?: number;
  };
  monthly: MonthlyTaste[];
}

export type CheckVerdict = "supported" | "not_supported" | "inconclusive" | "not_evaluable";

export interface Judgement {
  verdict: CheckVerdict;
  comparison: Comparison | null;
  value_with: number | null;
  value_without: number | null;
}

export interface Hypothesis {
  id: number;
  title: string;
  description: string;
  uncertainty: string | null;
  created_at: string;
  tags: string[];
  metric: "like_rate" | "mean_score";
  direction: "higher" | "lower";
  genres: string[];
  judgement: Judgement;
  revised_from: string | null; // title of the refuted hypothesis that this one replaces
}

export interface HypothesesState {
  gemini_enabled: boolean;
  // `built.payload` is exactly what the next request sends to Gemini.
  preview: { needed: number; built: { payload: { tags: unknown[] }; withheld_tags: string[] } };
  hypotheses: Hypothesis[];
}

export interface StrataState {
  gemini_enabled: boolean;
  ready: boolean; // enough months to ask Gemini
  // In order; months are YYYY-MM, both inclusive.
  strata: { start: string; end: string; name: string; description: string; tags: string[] }[];
}

export interface DailySong {
  track: TrackSummary;
  label: string; // why the app chose it
  answered: boolean; // rated on this record
}

export interface DailyRecord {
  day: string; // YYYY-MM-DD
  songs: DailySong[];
}

export interface NextSong {
  spotify_id: string;
  spotify_url: string;
  title: string;
  artists: string[];
  image_url: string | null;
  track_id: number | null; // null: not in the library yet
  verdict: Verdict;
  reason: string | null;
}

export interface Station {
  id: string;
  label: string;
  hypothesis: string | null;
}

export interface NextPage {
  songs: NextSong[];
  stations: Station[];
  spotify: "ok" | "disconnected" | "unavailable";
  gemini: boolean;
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

// For error pages that are not the API's own JSON (for example a timeout from the host).
export function statusMessage(status: number): string {
  if (status === 504) return "時間がかかりすぎて途中で止まりました。もう一度試してください。";
  if (status === 502 || status === 503) return `サーバーが応答しませんでした（${status}）。少し待ってからもう一度試してください。`;
  if (status >= 500) return `サーバーでエラーが起きました（${status}）。`;
  return `うまくいきませんでした（${status}）。`;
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
    const detail = typeof body.detail === "string" ? body.detail : statusMessage(response.status);
    throw new ApiError(detail, response.status);
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

function query(params: Record<string, string | number | boolean | (string | number)[] | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "" || value === false) continue;
    for (const v of Array.isArray(value) ? value : [value]) search.append(key, String(v));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

const json = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  login: (username: string, password: string) => request<void>("/api/auth/login", json("POST", { username, password })),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
  daily: () => request<DailyRecord>("/api/daily"),

  analysis: () => request<TasteReport>("/api/analysis"),
  months: () => request<MonthlyTaste[]>("/api/months"),
  month: (month: string) => request<MonthDetail>(`/api/months/${encodeURIComponent(month)}`),

  strata: () => request<StrataState>("/api/strata"),
  nameStrata: () => request<StrataState>("/api/strata/generate", { method: "POST" }),

  tracks: (filter: TrackFilterParams = {}) => request<TrackSummary[]>(`/api/tracks${query({ ...filter })}`),
  addTrack: (title: string, artists: string[], album: string | null) =>
    request<{ track: TrackSummary; possible_duplicates: TrackSummary[] }>("/api/tracks", json("POST", { title, artists, album })),
  deleteTrack: (id: number) => request<void>(`/api/tracks/${id}`, { method: "DELETE" }),
  rate: (id: number, rating: RatingInput) => request<TrackSummary>(`/api/tracks/${id}/rating`, json("PUT", rating)),
  clearRating: (id: number) => request<TrackSummary>(`/api/tracks/${id}/rating`, { method: "DELETE" }),
  setTags: (id: number, tagIds: number[], reviewed: boolean | null) =>
    request<TrackSummary>(`/api/tracks/${id}/tags`, json("PUT", { tag_ids: tagIds, reviewed })),

  queue: (skip: number[]) => request<QueueState>(`/api/queue${query({ skip })}`),
  submitQueue: (id: number, rating: RatingInput, tagIds: number[]) =>
    request<TrackSummary>(`/api/queue/${id}`, json("POST", { rating, tag_ids: tagIds })),

  tags: () => request<TagSummary[]>("/api/tags"),
  createTag: (name: string, description: string | null) => request<TagSummary>("/api/tags", json("POST", { name, description })),
  updateTag: (id: number, name: string, description: string | null) =>
    request<TagSummary>(`/api/tags/${id}`, json("PUT", { name, description })),
  mergeTag: (id: number, targetId: number) => request<TagSummary>(`/api/tags/${id}/merge`, json("POST", { target_id: targetId })),
  tagSuggestionState: () => request<{ gemini_enabled: boolean }>("/api/tag-suggestions"),
  suggestTags: (trackId: number, comment: string) =>
    request<{ known: number[]; new: string[] }>("/api/tag-suggestions", json("POST", { track_id: trackId, comment })),
  deleteTag: (id: number) => request<void>(`/api/tags/${id}`, { method: "DELETE" }),

  hypotheses: () => request<HypothesesState>("/api/hypotheses"),
  generateHypotheses: () => request<{ created: number; known: number; dropped: number }>("/api/hypotheses/generate", { method: "POST" }),
  reviseHypothesis: (id: number) =>
    request<{ created: number; known: number; dropped: number; refuted: number }>(`/api/hypotheses/${id}/revise`, { method: "POST" }),
  dismissHypothesis: (id: number) => request<void>(`/api/hypotheses/${id}`, { method: "DELETE" }),
  next: (station: string | null, seen: string[]) => request<NextPage>(`/api/next${query({ station: station ?? undefined, seen: seen.slice(-300) })}`),
  answerNext: (spotifyId: string, verdict: "like" | "dislike" | null) => request<NextSong>(`/api/next/${spotifyId}`, json("PUT", { verdict })),

  spotifyStatus: () => request<SpotifyStatus>("/api/spotify/status"),
  spotifyLogin: () => request<{ authorize_url: string }>("/api/spotify/login", { method: "POST" }),
  spotifyPlaylists: (offset: number) => request<PlaylistPage>(`/api/spotify/playlists${query({ offset })}`),
  createSpotifyPlaylist: (name: string, scores: number[], isPublic: boolean) =>
    request<PlaylistCreated>("/api/spotify/playlists", json("POST", { name, scores, public: isPublic })),
  spotifySearch: (q: string, offset: number) => request<SearchResult>(`/api/spotify/search${query({ q, offset })}`),
  spotifyAdd: (spotifyId: string) => request<ImportSummary>("/api/spotify/tracks", json("POST", { spotify_id: spotifyId })),
  spotifyImport: (sources: Origin[], savedMax: number) =>
    request<ImportResult>("/api/spotify/import", json("POST", { sources, saved_max: savedMax })),
  disconnectPreview: () => request<DisconnectPreview>("/api/spotify/disconnect"),
  disconnect: () => request<{ deleted_tracks: number; unlinked_tracks: number }>("/api/spotify/disconnect", json("POST", { confirm: true })),
};

export const EXPORT_CSV_URL = "/api/export/tracks.csv";
