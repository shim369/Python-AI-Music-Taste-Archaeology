"use client";

import { useState } from "react";

import { api, type SearchItem } from "@/lib/api";
import { type GenreSeed, genreQuery } from "@/lib/hypotheses";
import { useAction } from "@/lib/useLoad";
import SpotifyPlayer from "./SpotifyPlayer";

// New music by genre. The search runs only when the user presses a genre, and its results
// go to this page alone: Spotify's policy forbids passing them to an AI model.
export default function GenreDiscovery({ seeds, onAdded }: { seeds: GenreSeed[]; onAdded: () => Promise<void> }) {
  const [seed, setSeed] = useState<GenreSeed | null>(null);
  const [items, setItems] = useState<SearchItem[] | null>(null);
  const [next, setNext] = useState<number | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const action = useAction();

  function search(target: GenreSeed, offset: number) {
    return action.run(async () => {
      setSeed(target);
      setItems(null);
      setPlaying(null);
      const page = await api.spotifySearch(genreQuery(target.genre), offset);
      setItems(page.items.filter((item) => !item.in_library));
      const following = page.offset + page.limit;
      setNext(page.items.length > 0 && following < Math.min(page.total, 1000) ? following : null);
    });
  }

  return (
    <>
      <div className="chips">
        {seeds.map((s) => (
          <button key={s.genre} type="button" className={s.genre === seed?.genre ? "chip on" : "chip"} disabled={action.busy} onClick={() => search(s, 0)}>
            {s.genre}
          </button>
        ))}
      </div>
      {seed && <p className="meta small">仮説「{seed.hypothesis}」のタグから Gemini が連想したジャンル</p>}
      {action.error && <p className="form-error" role="alert">{action.error}</p>}
      {items && items.length === 0 && <p className="meta">このジャンルで、まだ登録していない曲は見つかりませんでした。</p>}
      {items && items.length > 0 && (
        <ul className="search-results discovery">
          {items.map((item) => (
            <li key={item.spotify_id}>
              <div className="row static">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                {item.image_url ? <img src={item.image_url} alt="" width={48} height={48} /> : <span className="cover" />}
                <span>
                  <strong>
                    {item.spotify_url ? (
                      <a href={item.spotify_url} target="_blank" rel="noreferrer">
                        {item.name}
                      </a>
                    ) : (
                      item.name
                    )}
                  </strong>
                  <br />
                  <span className="meta small">{item.artists.join(", ")}</span>
                </span>
                <span className="row-actions">
                  <button type="button" className="secondary" onClick={() => setPlaying(playing === item.spotify_id ? null : item.spotify_id)}>
                    {playing === item.spotify_id ? "閉じる" : "聴く"}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={action.busy || item.in_library}
                    onClick={async () => {
                      if (await action.run(() => api.spotifyAdd(item.spotify_id))) {
                        setItems((list) => list?.map((x) => (x.spotify_id === item.spotify_id ? { ...x, in_library: true } : x)) ?? null);
                        await onAdded();
                      }
                    }}
                  >
                    {item.in_library ? "追加済み" : "評価待ちに追加"}
                  </button>
                </span>
              </div>
              {playing === item.spotify_id && <SpotifyPlayer url={item.spotify_url} title={item.name} />}
            </li>
          ))}
        </ul>
      )}
      {seed && next !== null && (
        <button type="button" className="secondary" disabled={action.busy} onClick={() => search(seed, next)}>
          ほかの曲を探す
        </button>
      )}
    </>
  );
}
