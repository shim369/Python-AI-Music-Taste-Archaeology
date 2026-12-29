"use client";

import { useState } from "react";

import { api, type TagSummary } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

type Suggestion = { name: string; tag: TagSummary | null }; // null: the tag does not exist yet

// Gemini words tags from the comment; the user picks the ones that fit. Only the comment and
// the names of the tags are sent, and only when the button is pressed.
export default function TagSuggestions({
  trackId,
  comment,
  tags,
  tagIds,
  onPick,
}: {
  trackId: number;
  comment: string;
  tags: TagSummary[];
  tagIds: number[];
  onPick: (tag: TagSummary) => void;
}) {
  const { data: state } = useLoad(api.tagSuggestionState);
  const asking = useAction();
  const adding = useAction();
  const [found, setFound] = useState<Suggestion[] | null>(null);
  if (!state?.gemini_enabled) return null;

  const ask = () =>
    asking.run(async () => {
      setFound(null);
      const { known, new: names } = await api.suggestTags(trackId, comment);
      setFound([
        ...tags.filter((t) => known.includes(t.id)).map((tag) => ({ name: tag.name, tag })),
        ...names.map((name) => ({ name, tag: null })),
      ]);
    });

  const pick = (chosen: Suggestion) =>
    adding.run(async () => {
      const tag = chosen.tag ?? (await api.createTag(chosen.name, null));
      setFound((list) => list?.map((s) => (s === chosen ? { ...s, tag } : s)) ?? null);
      onPick(tag);
    });

  const open = found?.filter((s) => !s.tag || !tagIds.includes(s.tag.id)) ?? [];
  const error = asking.error ?? adding.error;
  return (
    <div className="tag-suggestions">
      <button type="button" className="secondary" disabled={!comment.trim() || asking.busy} onClick={ask}>
        {asking.busy ? "考えています…" : "コメントからタグ案を出す"}
      </button>
      <p className="meta small">コメントとタグの名前だけを Gemini に送ります。無料枠では、送った内容が Google の製品の改善に使われます。</p>
      <div role="status">
        {found?.length === 0 && <p className="meta small">タグにできる言葉は見つかりませんでした。</p>}
        {open.length > 0 && (
          <div className="chips" role="group" aria-label="タグ案">
            {open.map((s) => (
              <button key={s.name} type="button" className="chip suggested" disabled={adding.busy} onClick={() => pick(s)}>
                + {s.name}
                {!s.tag && <span className="meta small">新しいタグ</span>}
              </button>
            ))}
          </div>
        )}
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
    </div>
  );
}
