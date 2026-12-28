"use client";

import { type FormEvent, useState } from "react";

import type { RatingInput, TagSummary, TrackSummary, Verdict } from "@/lib/api";
import { ORIGIN_LABELS, SPOTIFY_ATTRIBUTION, VERDICT_LABELS, VERDICTS } from "@/lib/labels";

export interface EditorValues {
  rating: RatingInput;
  tagIds: number[];
  tagsReviewed: boolean;
}

export function TrackHeader({ track }: { track: TrackSummary }) {
  return (
    <div className="track-header">
      <h3>{track.title}</h3>
      <p className="meta">{[track.artists.join(", "), track.album].filter(Boolean).join(" / ")}</p>
      <p className="meta small">
        ID: {track.pseudonym}・登録元: {track.origins.map((o) => ORIGIN_LABELS[o]).join("、") || "—"}
        {track.spotify_url && (
          <>
            ・
            <a href={track.spotify_url} target="_blank" rel="noreferrer">
              Spotifyで開く
            </a>
          </>
        )}
      </p>
      {track.metadata_source === "spotify" && <p className="meta small">{SPOTIFY_ATTRIBUTION}</p>}
    </div>
  );
}

// Rating and tag form shared by the library and the rating queue.
export default function TrackEditor({
  track,
  tags,
  submitLabel,
  forceReviewed = false,
  busy = false,
  onSubmit,
}: {
  track: TrackSummary;
  tags: TagSummary[];
  submitLabel: string;
  forceReviewed?: boolean;
  busy?: boolean;
  onSubmit: (values: EditorValues) => void;
}) {
  const [verdict, setVerdict] = useState<Verdict>(track.verdict === "unrated" && forceReviewed ? "like" : track.verdict);
  const [score, setScore] = useState<number | null>(track.score);
  const [comment, setComment] = useState(track.comment ?? "");
  const [tagIds, setTagIds] = useState<number[]>(track.tag_ids);
  const [reviewed, setReviewed] = useState(track.tags_reviewed);

  function toggleTag(id: number) {
    setTagIds((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    onSubmit({
      rating: { verdict, score, comment: comment.trim() || null },
      tagIds,
      tagsReviewed: forceReviewed || reviewed,
    });
  }

  const verdicts = forceReviewed ? VERDICTS.filter((v) => v !== "unrated") : VERDICTS;
  return (
    <form className="editor" onSubmit={submit}>
      <fieldset>
        <legend>評価</legend>
        <div className="segmented">
          {verdicts.map((v) => (
            <label key={v} className={v === verdict ? "on" : undefined}>
              <input type="radio" name={`verdict-${track.id}`} value={v} checked={v === verdict} onChange={() => setVerdict(v)} />
              {VERDICT_LABELS[v]}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>5段階評価（任意）</legend>
        <div className="segmented">
          {[null, 1, 2, 3, 4, 5].map((s) => (
            <label key={s ?? "none"} className={s === score ? "on" : undefined}>
              <input type="radio" name={`score-${track.id}`} checked={s === score} onChange={() => setScore(s)} />
              {s ?? "なし"}
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>主観タグ</legend>
        {tags.length === 0 ? (
          <p className="meta small">タグはまだありません。Tags で作れます。</p>
        ) : (
          <div className="chips">
            {tags.map((tag) => (
              <label key={tag.id} className={tagIds.includes(tag.id) ? "chip on" : "chip"}>
                <input type="checkbox" checked={tagIds.includes(tag.id)} onChange={() => toggleTag(tag.id)} />
                {tag.name}
              </label>
            ))}
          </div>
        )}
        {forceReviewed ? (
          <p className="meta small">保存すると「タグ付け完了」になります。付けなかったタグは「この曲には当てはまらない」として分析に使われます。</p>
        ) : (
          <label className="check">
            <input type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} />
            タグ付け完了（付けなかったタグは当てはまらないとして分析に使う）
          </label>
        )}
      </fieldset>
      <label className="field">
        コメント（任意）
        <textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={5000} rows={2} />
      </label>
      <button type="submit" className="primary" disabled={busy}>
        {busy ? "保存中…" : submitLabel}
      </button>
    </form>
  );
}
