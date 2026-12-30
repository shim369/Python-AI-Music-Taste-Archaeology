"use client";

import { type FormEvent, useMemo, useState } from "react";

import Loading from "@/components/Loading";
import Page from "@/components/Page";
import SpotifyCredit from "@/components/SpotifyCredit";
import SpotifyLink from "@/components/SpotifyLink";
import TrackEditor, { TrackHeader } from "@/components/TrackEditor";
import { api, EXPORT_CSV_URL, type TrackSummary, type Verdict } from "@/lib/api";
import { VERDICT_LABELS, VERDICTS } from "@/lib/labels";
import { useAction, useLoad } from "@/lib/useLoad";

export default function LibraryPage() {
  const [q, setQ] = useState("");
  const [verdicts, setVerdicts] = useState<Verdict[]>([]);
  const [tagId, setTagId] = useState<number | null>(null);
  const [unreviewed, setUnreviewed] = useState(false);
  const filter = useMemo(
    () => ({ q, verdict: verdicts, tag_id: tagId === null ? undefined : [tagId], tags_unreviewed: unreviewed }),
    [q, verdicts, tagId, unreviewed],
  );
  const tracks = useLoad(() => api.tracks(filter), [filter]);
  const tags = useLoad(api.tags);
  const [openId, setOpenId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const save = useAction();

  function toggleVerdict(v: Verdict) {
    setVerdicts((vs) => (vs.includes(v) ? vs.filter((x) => x !== v) : [...vs, v]));
  }

  async function remove(track: TrackSummary) {
    if (!window.confirm(`「${track.title}」を削除しますか？評価・履歴・タグ付けも消えます。`)) return;
    if (await save.run(() => api.deleteTrack(track.id))) {
      setOpenId(null);
      setNotice(`「${track.title}」を削除しました。`);
      await tracks.reload();
    }
  }

  const list = tracks.data ?? [];
  return (
    <Page
      kicker="LIBRARY"
      title="ライブラリ"
      lead="登録した曲の一覧です。曲を選ぶと評価とタグを編集できます。"
      footer={list.some((t) => t.metadata_source === "spotify") ? <SpotifyCredit /> : undefined}
    >
      <AddTrack
        onAdded={async (message) => {
          setNotice(message);
          await tracks.reload();
        }}
      />
      <section className="filters" aria-label="絞り込み">
        <label className="field grow">
          検索（曲名・アーティスト・アルバム）
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} />
        </label>
        <div className="chips" role="group" aria-label="評価">
          {VERDICTS.map((v) => (
            <label key={v} className={verdicts.includes(v) ? "chip on" : "chip"}>
              <input type="checkbox" checked={verdicts.includes(v)} onChange={() => toggleVerdict(v)} />
              {VERDICT_LABELS[v]}
            </label>
          ))}
        </div>
        <label className="field">
          タグ
          <select value={tagId ?? ""} onChange={(e) => setTagId(e.target.value ? Number(e.target.value) : null)}>
            <option value="">すべて</option>
            {(tags.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={unreviewed} onChange={(e) => setUnreviewed(e.target.checked)} />
          タグ付けが終わっていない曲だけ
        </label>
        <a className="secondary link-button" href={EXPORT_CSV_URL}>
          CSVでエクスポート
        </a>
      </section>
      {notice && <p className="notice">{notice}</p>}
      {(tracks.error ?? tags.error) && <p className="form-error" role="alert">{tracks.error ?? tags.error}</p>}
      {tracks.data && <p className="meta">{list.length}曲</p>}
      {!tracks.data && !tracks.error && <Loading />}
      <ul className="library">
        {list.map((track) => (
          <li key={track.id} className={openId === track.id ? "open" : undefined}>
            <button type="button" className="row" onClick={() => setOpenId(openId === track.id ? null : track.id)} aria-expanded={openId === track.id}>
              <span className="name">
                {track.title}
                <span className="meta small"> {track.artists.join(", ")}</span>
              </span>
              <span className="tags small">{track.tags.join("・")}</span>
              <span className={`verdict ${track.verdict}`}>
                {VERDICT_LABELS[track.verdict]}
                {track.score !== null && ` ★${track.score}`}
              </span>
            </button>
            <SpotifyLink url={track.spotify_url} title={track.title} />
            {openId === track.id && tags.data && (
              <div className="panel">
                <TrackHeader track={track} />
                <TrackEditor
                  track={track}
                  tags={tags.data}
                  submitLabel="保存"
                  busy={save.busy}
                  onTagCreated={() => void tags.reload()}
                  onSubmit={async (values) => {
                    const ok = await save.run(async () => {
                      await api.rate(track.id, values.rating);
                      await api.setTags(track.id, values.tagIds, values.tagsReviewed);
                    });
                    if (ok) {
                      setNotice(`「${track.title}」を保存しました。`);
                      await tracks.reload();
                    }
                  }}
                />
                {save.error && <p className="form-error">{save.error}</p>}
                <button type="button" className="danger" onClick={() => remove(track)}>
                  この曲を削除
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </Page>
  );
}

function AddTrack({ onAdded }: { onAdded: (message: string) => Promise<void> }) {
  const action = useAction();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const title = String(data.get("title") ?? "").trim();
    const artists = String(data.get("artists") ?? "")
      .split(/[,、]/)
      .map((a) => a.trim())
      .filter(Boolean);
    const album = String(data.get("album") ?? "").trim() || null;
    let message = "";
    const ok = await action.run(async () => {
      const result = await api.addTrack(title, artists, album);
      const near = result.possible_duplicates.map((t) => `「${t.title}」`).join("、");
      message = `「${result.track.title}」を登録しました。評価待ちに入っています。${near ? `似た曲があります: ${near}` : ""}`;
    });
    if (ok) {
      form.reset();
      await onAdded(message);
    }
  }
  return (
    <details className="panel add-track">
      <summary>Spotify にない曲を手動で登録</summary>
      <form onSubmit={submit} className="inline-form">
        <label className="field grow">
          曲名
          <input name="title" required maxLength={500} />
        </label>
        <label className="field grow">
          アーティスト（複数は「,」で区切る）
          <input name="artists" required />
        </label>
        <label className="field grow">
          アルバム（任意）
          <input name="album" maxLength={500} />
        </label>
        <button type="submit" className="primary" disabled={action.busy}>
          登録
        </button>
      </form>
      {action.error && <p className="form-error">{action.error}</p>}
    </details>
  );
}
