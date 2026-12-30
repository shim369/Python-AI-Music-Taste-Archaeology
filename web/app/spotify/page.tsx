"use client";

import { type FormEvent, useEffect, useState } from "react";

import Loading from "@/components/Loading";
import Page from "@/components/Page";
import SpotifyCredit from "@/components/SpotifyCredit";
import { api, EXPORT_CSV_URL, type ImportResult, type Origin, type SearchResult } from "@/lib/api";
import { LIBRARY_SOURCES, ORIGIN_LABELS } from "@/lib/labels";
import { useAction, useLoad } from "@/lib/useLoad";

const RETURN_MESSAGES: Record<string, string> = {
  connected: "Spotify に接続しました。",
  cancelled: "Spotify でのログインがキャンセルされました。",
  failed: "Spotify でのログインに失敗しました。もう一度お試しください。",
  unavailable: "Spotify に接続できませんでした。時間をおいてお試しください。",
};

export default function SpotifyPage() {
  const status = useLoad(api.spotifyStatus);
  const login = useAction();
  const [returned, setReturned] = useState<string | null>(null);

  // Spotify sends the browser back here with ?spotify=connected or ?spotify=error&reason=...
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const result = params.get("spotify");
    if (!result) return;
    setReturned(result === "connected" ? RETURN_MESSAGES.connected : (RETURN_MESSAGES[params.get("reason") ?? ""] ?? RETURN_MESSAGES.failed));
    window.history.replaceState(null, "", window.location.pathname);
  }, []);

  async function connect() {
    let url = "";
    if (await login.run(async () => (url = (await api.spotifyLogin()).authorize_url))) window.location.assign(url);
  }

  const s = status.data;
  return (
    <Page kicker="SPOTIFY" title="Spotify から取り込む" lead="取り込んだ曲は「評価待ち」になります。順位・再生回数・再生日時は保存しません。" footer={<SpotifyCredit />}>
      {returned && <p className="notice">{returned}</p>}
      {status.error && <p className="form-error" role="alert">{status.error}</p>}
      {!s && !status.error && <Loading />}
      {s && !s.configured && <p className="panel">Spotify 連携は未設定です（MUSIC_TASTE_SPOTIFY_CLIENT_ID）。手動登録だけでも使えます。</p>}
      {s && s.configured && !s.connected && (
        <section className="panel">
          <p>Spotify にログインすると、検索と取り込みができます。</p>
          <button type="button" className="primary" onClick={connect} disabled={login.busy}>
            Spotify でログイン
          </button>
          <p className="meta small">保存済み・よく聴く曲・再生履歴の読み取りと、プレイリストの読み取り・作成権限を要求します。</p>
          {login.error && <p className="form-error">{login.error}</p>}
        </section>
      )}
      {s?.connected && (
        <>
          <p className="meta">Spotify に接続中: {s.display_name ?? "アカウント名は未取得"}</p>
          {s.songs > 0 && (
            <p className="meta">
              曲名とジャケットは、1日ごとに Spotify から読み直します。いま読めている曲: {s.songs_named} / {s.songs}曲
            </p>
          )}
          {s.names_error && <p className="form-error" role="alert">曲名を読めませんでした。{s.names_error}</p>}
          {!s.playlist_ready && (
            <section className="panel">
              <p>プレイリスト機能には追加の権限が必要です。データを削除せずに再連携できます。</p>
              <button type="button" className="primary" onClick={connect} disabled={login.busy}>Spotify を再連携</button>
              {login.error && <p className="form-error" role="alert">{login.error}</p>}
            </section>
          )}
          <Search />
          <LibraryImport />
        </>
      )}
      {s?.configured && <Disconnect connected={s.connected} onDone={status.reload} />}
    </Page>
  );
}

function Search() {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<SearchResult | null>(null);
  const [current, setCurrent] = useState<{ q: string; offset: number } | null>(null);
  const action = useAction();
  const [notice, setNotice] = useState<string | null>(null);

  async function load(q: string, offset: number) {
    setCurrent({ q, offset });
    await action.run(async () => setResult(await api.spotifySearch(q, offset)));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (query.trim()) await load(query.trim(), 0);
  }

  async function add(id: string, name: string) {
    let created = false;
    if (await action.run(async () => (created = (await api.spotifyAdd(id)).skipped === 0))) {
      setNotice(created ? `「${name}」を登録しました。評価待ちに入っています。` : "この曲は登録できませんでした（ローカルファイルなど）。");
      if (current) await load(current.q, current.offset);
    }
  }

  return (
    <section className="panel">
      <h2 className="section-title">検索して登録</h2>
      <form className="inline-form" onSubmit={submit}>
        <label className="field grow">
          曲名・アーティスト名
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <button type="submit" className="primary" disabled={action.busy}>
          検索
        </button>
      </form>
      {notice && <p className="notice">{notice}</p>}
      {action.error && <p className="form-error">{action.error}</p>}
      {result && result.items.length === 0 && <p className="meta">見つかりませんでした。</p>}
      {result && result.items.length > 0 && (
        <>
          <p className="meta small">
            {result.offset + 1}〜{result.offset + result.items.length}件目 / 約{result.total}件
          </p>
          <ul className="search-results">
            {result.items.map((item) => (
              <li key={item.spotify_id} className="row static">
                {item.image_url ? <img src={item.image_url} alt="" width={48} height={48} /> : <span className="cover" />}
                <span className="name">
                  {item.name}
                  <span className="meta small"> {[item.artists.join(", "), item.album].filter(Boolean).join(" / ")}</span>
                  {item.spotify_url && (
                    <a className="small" href={item.spotify_url} target="_blank" rel="noreferrer">
                      {" "}
                      Spotifyで開く
                    </a>
                  )}
                </span>
                <button type="button" className={item.in_library ? "secondary" : "primary"} disabled={item.in_library || action.busy} onClick={() => add(item.spotify_id, item.name)}>
                  {item.in_library ? "登録済み" : "登録"}
                </button>
              </li>
            ))}
          </ul>
          <div className="actions">
            <button type="button" className="secondary" disabled={result.offset === 0 || action.busy} onClick={() => current && load(current.q, Math.max(0, result.offset - result.limit))}>
              前の{result.limit}件
            </button>
            <button type="button" className="secondary" disabled={result.offset + result.items.length >= result.total || action.busy} onClick={() => current && load(current.q, result.offset + result.items.length)}>
              次の{result.limit}件
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function LibraryImport() {
  const [sources, setSources] = useState<Origin[]>(["saved"]);
  const [savedMax, setSavedMax] = useState(200);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [progress, setProgress] = useState<string | null>(null);
  const action = useAction();

  function toggle(origin: Origin) {
    setSources((s) => (s.includes(origin) ? s.filter((o) => o !== origin) : [...s, origin]));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (sources.length === 0) return action.setError("取り込み元を1つ以上選んでください。");
    // One request per source keeps each request short and shows how far it got.
    // Every source is saved as soon as it finishes, and importing again is safe.
    const done: ImportResult = { results: [], error: null };
    setResult(null);
    await action.run(async () => {
      try {
        for (const [i, source] of sources.entries()) {
          setProgress(`${ORIGIN_LABELS[source]}（${i + 1}/${sources.length}）`);
          const part = await api.spotifyImport([source], savedMax);
          done.results.push(...part.results);
          if (part.error) {
            done.error = part.error;
            break;
          }
        }
      } finally {
        setProgress(null);
        setResult({ ...done });
      }
    });
  }

  return (
    <section className="panel">
      <h2 className="section-title">ライブラリから取り込み</h2>
      <form onSubmit={submit} className="stack-form">
        {LIBRARY_SOURCES.map(({ origin, label }) => (
          <label key={origin} className="check">
            <input type="checkbox" checked={sources.includes(origin)} onChange={() => toggle(origin)} />
            {label}
          </label>
        ))}
        <label className="field">
          保存済みの曲の最大件数（新しい順）
          <input type="number" min={50} max={2000} step={50} value={savedMax} onChange={(e) => setSavedMax(Number(e.target.value))} />
        </label>
        <button type="submit" className="primary" disabled={action.busy}>
          {action.busy ? `取り込み中… ${progress ?? ""}` : "取り込む"}
        </button>
      </form>
      {action.error && (
        <p className="form-error">
          {action.error}
          {result && result.results.length > 0 && "（ここまでの分は保存しました。もう一度取り込んでも重複しません）"}
        </p>
      )}
      {result && (result.results.length > 0 || result.error) && (
        <>
          {result.error && <p className="form-error">{result.error.detail}（ここまでの分は保存しました）</p>}
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>取り込み元</th>
                  <th>新規</th>
                  <th>手動登録に紐付け</th>
                  <th>登録済み</th>
                  <th>スキップ</th>
                </tr>
              </thead>
              <tbody>
                {result.results.map(({ source, summary }) => (
                  <tr key={source}>
                    <td className="name">{ORIGIN_LABELS[source]}</td>
                    <td>{summary.created}</td>
                    <td>{summary.linked}</td>
                    <td>{summary.existing}</td>
                    <td>{summary.skipped}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="meta small">スキップはローカルファイルなど、Spotify の ID がない曲です。</p>
        </>
      )}
    </section>
  );
}

function Disconnect({ connected, onDone }: { connected: boolean; onDone: () => Promise<void> }) {
  const preview = useLoad(api.disconnectPreview);
  const action = useAction();
  const [confirmed, setConfirmed] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const p = preview.data;
  if (!p || (!connected && p.spotify_tracks === 0 && p.linked_manual_tracks === 0)) return notice ? <p className="notice">{notice}</p> : null;

  async function disconnect() {
    let message = "";
    const ok = await action.run(async () => {
      const s = await api.disconnect();
      message = `Spotify の連携を解除しました（削除 ${s.deleted_tracks}曲、紐付け解除 ${s.unlinked_tracks}曲）。`;
    });
    if (ok) {
      setNotice(message);
      setConfirmed(false);
      await Promise.all([preview.reload(), onDone()]);
    }
  }

  return (
    <details className="panel danger-zone">
      <summary>{connected ? "連携を解除する" : "Spotify 由来のデータを削除"}</summary>
      <p>連携を解除すると、次の処理を行います。元には戻せません。</p>
      <ul>
        <li>保存している Spotify のログイン情報（トークン）を削除</li>
        <li>Spotify から取り込んだ曲 {p.spotify_tracks}曲を、評価・タグ付け・評価履歴とともに削除</li>
        <li>手動登録した曲 {p.linked_manual_tracks}曲から Spotify の情報（リンクなど）を削除。曲と評価は残ります</li>
        <li>タグそのものは残ります</li>
      </ul>
      <a className="secondary link-button" href={EXPORT_CSV_URL}>
        先に CSV でエクスポート（全曲）
      </a>
      <label className="check">
        <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
        上記の内容を確認しました
      </label>
      <button type="button" className="danger" disabled={!confirmed || action.busy} onClick={disconnect}>
        {connected ? "連携を解除してデータを削除" : "データを削除"}
      </button>
      {action.error && <p className="form-error">{action.error}</p>}
      <p className="meta small">
        Spotify 側でアプリへのアクセス許可も取り消す場合は、
        <a href="https://www.spotify.com/account/apps/" target="_blank" rel="noreferrer">
          Spotify のアカウントページ
        </a>
        で行ってください。
      </p>
    </details>
  );
}
