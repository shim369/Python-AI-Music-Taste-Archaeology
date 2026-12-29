import type { Finding, Origin, Verdict } from "./api";

export const VERDICTS: Verdict[] = ["like", "neutral", "dislike", "unrated"];

export const VERDICT_LABELS: Record<Verdict, string> = {
  like: "好き",
  neutral: "普通",
  dislike: "好きではない",
  unrated: "未評価",
};

export const ORIGIN_LABELS: Record<Origin, string> = {
  manual: "手動登録",
  search: "Spotify検索",
  saved: "保存済み",
  top_short: "トップ曲(4週間)",
  top_medium: "トップ曲(6か月)",
  top_long: "トップ曲(1年)",
  recent: "最近再生",
};

export const LIBRARY_SOURCES: { origin: Origin; label: string }[] = [
  { origin: "saved", label: "保存済みの曲（いいねした曲）" },
  { origin: "top_short", label: "よく聴く曲（直近4週間・最大50曲）" },
  { origin: "top_medium", label: "よく聴く曲（直近6か月・最大50曲）" },
  { origin: "top_long", label: "よく聴く曲（直近1年・最大50曲）" },
  { origin: "recent", label: "最近再生した曲（最大50曲）" },
];

// What the ratings say about songs with a tag, compared with the songs without it.
export const FINDING_LABELS: Record<Finding, string> = {
  higher: "好きになりやすい",
  lower: "好きになりにくい",
  no_practical_difference: "好みとは関係なさそう",
  unclear: "まだわからない",
  insufficient_data: "まだわからない",
};

// Policy: say that the metadata comes from Spotify and link back to it.
export const SPOTIFY_ATTRIBUTION = "楽曲情報・ジャケット画像の提供元: Spotify";

// Label colour of a month's record: red, or grey for a month without songs.
export function labelColor(songs: number): string {
  return songs > 0 ? "#d23a2c" : "#c9c2b6";
}

export function monthLabel(month: string): string {
  const [year, m] = month.split("-");
  return `${year}年${Number(m)}月`;
}
