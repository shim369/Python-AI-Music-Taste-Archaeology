"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import Loading from "@/components/Loading";
import Page from "@/components/Page";
import SpotifyCredit from "@/components/SpotifyCredit";
import { api, type Playlist, type PlaylistCreated } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useLoad";

export default function PlaylistsPage() {
  const status = useLoad(api.spotifyStatus);
  return (
    <Page kicker="SPOTIFY" title="プレイリスト" lead="星の評価からプレイリストを作り、Spotify のプレイリストを聴けます。" footer={<SpotifyCredit />}>
      {status.error && <p className="form-error" role="alert">{status.error}</p>}
      {!status.data && !status.error && <Loading />}
      {status.data && !status.data.playlist_ready && (
        <p className="panel">プレイリスト機能を使うには、<Link href="/spotify">Spotify の接続画面</Link>で接続または再連携してください。</p>
      )}
      {status.data?.playlist_ready && <PlaylistContent />}
    </Page>
  );
}

function PlaylistContent() {
  const tracks = useLoad(api.tracks);
  const [offset, setOffset] = useState(0);
  const playlists = useLoad(() => api.spotifyPlaylists(offset), [offset]);
  const [scores, setScores] = useState<number[]>([]);
  const [name, setName] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [created, setCreated] = useState<PlaylistCreated | null>(null);
  const [selected, setSelected] = useState<Playlist | null>(null);
  const action = useAction();
  const matches = tracks.data?.filter((track) => track.score !== null && scores.includes(track.score)) ?? [];
  const playlistPage = playlists.data?.offset === offset ? playlists.data : null;

  function toggle(score: number) {
    setScores((current) => current.includes(score) ? current.filter((value) => value !== score) : [...current, score]);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!scores.length) return action.setError("星を1つ以上選んでください。");
    setCreated(null);
    if (await action.run(async () => setCreated(await api.createSpotifyPlaylist(name, scores, isPublic)))) {
      if (offset === 0) await playlists.reload();
      else setOffset(0);
    }
  }

  return (
    <>
      <section className="panel">
        <h2 className="section-title">星の評価から作成</h2>
        <form className="stack-form" onSubmit={submit}>
          <fieldset>
            <legend>星の数（複数選択可）</legend>
            {[1, 2, 3, 4, 5].map((score) => (
              <label className="check" key={score}>
                <input type="checkbox" checked={scores.includes(score)} onChange={() => toggle(score)} />星 {score}
              </label>
            ))}
          </fieldset>
          {tracks.error && <p className="form-error" role="alert">{tracks.error}</p>}
          {tracks.data && <p className="meta">該当 {matches.length} 曲。Spotify に紐付いていない曲は除外されます。</p>}
          <label className="field">プレイリスト名<input required maxLength={100} value={name} onChange={(event) => setName(event.target.value)} /></label>
          <label className="field">公開範囲
            <select value={isPublic ? "public" : "private"} onChange={(event) => setIsPublic(event.target.value === "public")}>
              <option value="private">非公開</option>
              <option value="public">公開</option>
            </select>
          </label>
          <button type="submit" className="primary" disabled={action.busy || !tracks.data || matches.length === 0}>{action.busy ? "作成中…" : "Spotify に作成"}</button>
        </form>
        {action.error && <p className="form-error" role="alert">{action.error}</p>}
        {created && <p className="notice">「<a href={created.playlist.spotify_url} target="_blank" rel="noreferrer">{created.playlist.name}</a>」を作成しました（{created.added}曲、除外 {created.skipped}曲）。</p>}
      </section>
      <section className="panel">
        <h2 className="section-title">Spotify のプレイリスト</h2>
        <p className="meta">再生・停止はプレーヤー内で操作します。再生できる内容は Spotify のログイン状態などによって異なります。</p>
        {selected && <iframe key={selected.id} className="spotify-player" src={`https://open.spotify.com/embed/playlist/${selected.id}`} title={`Spotifyプレーヤー: ${selected.name}`} height={352} allow="autoplay; clipboard-write; encrypted-media; fullscreen; picture-in-picture" />}
        {playlists.error && (
          <div>
            <p className="form-error" role="alert">{playlists.error}</p>
            <button type="button" className="secondary" onClick={() => void playlists.reload()}>再読み込み</button>
            {offset > 0 && <button type="button" className="secondary" onClick={() => setOffset(Math.max(0, offset - 50))}>前へ戻る</button>}
          </div>
        )}
        {!playlistPage && !playlists.error && <Loading />}
        {playlistPage && playlistPage.items.length === 0 && <p className="meta">プレイリストがありません。</p>}
        {playlistPage && (
          <>
            <ul className="search-results">
              {playlistPage.items.map((playlist) => (
                <li key={playlist.id} className="row static">
                  {playlist.image_url ? <img src={playlist.image_url} alt="" width={48} height={48} /> : <span className="cover" />}
                  <span className="name">{playlist.name} <a className="small" href={playlist.spotify_url} target="_blank" rel="noreferrer">Spotifyで開く</a></span>
                  <button type="button" className="secondary" onClick={() => setSelected(playlist)}>再生画面を開く</button>
                </li>
              ))}
            </ul>
            <p className="meta small">{playlistPage.total}件</p>
            <div className="actions">
              <button type="button" className="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>前へ</button>
              <button type="button" className="secondary" disabled={!playlistPage.has_next} onClick={() => setOffset(offset + 50)}>次へ</button>
            </div>
          </>
        )}
      </section>
    </>
  );
}
