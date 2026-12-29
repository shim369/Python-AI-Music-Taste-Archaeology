"use client";

import { useState } from "react";

import Loading from "@/components/Loading";
import Page from "@/components/Page";
import SpotifyPlayer from "@/components/SpotifyPlayer";
import TrackEditor, { TrackHeader } from "@/components/TrackEditor";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

export default function QueuePage() {
  const [skipped, setSkipped] = useState<number[]>([]);
  const queue = useLoad(() => api.queue(skipped), [skipped]);
  const tags = useLoad(api.tags);
  const action = useAction();
  const [done, setDone] = useState<string | null>(null);

  const next = queue.data?.next ?? null;
  const error = queue.error ?? tags.error;

  return (
    <Page kicker="RATING QUEUE" title="評価待ちの曲" lead="1曲ずつ評価とタグを付けます。タグは付けたものだけでなく、付けなかったものも「当てはまらない」として分析に使います。">
      {error && <p className="form-error" role="alert">{error}</p>}
      {!error && (!queue.data || (next && !tags.data)) && <Loading />}
      {queue.data && (
        <p className="meta">
          評価待ち {queue.data.size}曲{skipped.length > 0 && `（このページで飛ばした ${skipped.length}曲を除く）`}
        </p>
      )}
      {done && <p className="notice">{done}</p>}
      {queue.data && !next && (
        <div className="status">
          <p>{queue.data.size === 0 ? "評価待ちの曲はありません。" : "飛ばした曲だけが残っています。"}</p>
          {skipped.length > 0 && (
            <button type="button" className="secondary" onClick={() => setSkipped([])}>
              飛ばした曲に戻る
            </button>
          )}
        </div>
      )}
      {next && tags.data && (
        <section className="panel">
          <TrackHeader track={next} />
          <SpotifyPlayer key={`player-${next.id}`} url={next.spotify_url} title={next.title} />
          <TrackEditor
            key={next.id}
            track={next}
            tags={tags.data}
            submitLabel="保存して次へ"
            forceReviewed
            busy={action.busy}
            onTagCreated={() => void tags.reload()}
            onSubmit={async (values) => {
              const ok = await action.run(() => api.submitQueue(next.id, values.rating, values.tagIds));
              if (ok) {
                setDone(`「${next.title}」を保存しました。`);
                await queue.reload();
              }
            }}
          />
          {action.error && <p className="form-error">{action.error}</p>}
          <button type="button" className="secondary" onClick={() => setSkipped((s) => [...s, next.id])}>
            あとで（飛ばす）
          </button>
        </section>
      )}
    </Page>
  );
}
