"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import "./listen.css";

import AskGemini from "@/components/AskGemini";
import Header from "@/components/Header";
import { PageTitle } from "@/components/Page";
import SpotifyLink from "@/components/SpotifyLink";
import { api, type NextPage, type NextSong } from "@/lib/api";
import { SPOTIFY_ATTRIBUTION } from "@/lib/labels";
import { useAction } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";

const AHEAD = 3; // fetch more songs once this few are left

const ids = (songs: NextSong[]) => songs.map((s) => s.spotify_id);

export default function ListenPage() {
  const [page, setPage] = useState<Omit<NextPage, "songs"> | null>(null);
  const [station, setStation] = useState<string | null>(null);
  const [songs, setSongs] = useState<NextSong[] | null>(null); // null while a station is being tuned in
  const [index, setIndex] = useState(0);
  const [started, setStarted] = useState(false);
  const [asking, setAsking] = useState(false);
  const [record, setRecord] = useState(0); // counts the stations tuned in: each gets its own player
  const loading = useAction();
  const answering = useAction();
  const { run: load } = loading;
  const visit = useRef(0); // answers that arrive after another station was chosen are ignored
  const more = useRef<"idle" | "busy" | "none">("idle");

  const tune = useCallback(
    (next: string | null) => {
      const now = ++visit.current;
      more.current = "idle";
      setStation(next);
      setSongs(null);
      setIndex(0);
      void load(async () => {
        const { songs: first, ...rest } = await api.next(next, []);
        if (visit.current !== now) return;
        setPage(rest);
        setSongs(first);
        setRecord(now);
      });
    },
    [load],
  );
  useEffect(() => tune(null), [tune]);

  // The list never ends as long as there is anything left to play.
  useEffect(() => {
    if (!songs?.length || index < songs.length - AHEAD || more.current !== "idle") return;
    const now = visit.current;
    more.current = "busy";
    api.next(station, ids(songs)).then(
      ({ songs: found }) => {
        if (visit.current !== now) return;
        more.current = found.length > 0 ? "idle" : "none";
        setSongs((list) => {
          const shown = new Set(ids(list ?? []));
          return [...(list ?? []), ...found.filter((s) => !shown.has(s.spotify_id))];
        });
      },
      () => visit.current === now && (more.current = "none"), // what is on the page still plays
    );
  }, [songs, index, station]);

  const uris = useMemo(() => songs?.map((s) => `spotify:track:${s.spotify_id}`) ?? [], [songs]);
  const count = uris.length;
  const sound = useNeedleSound({
    uris,
    record: count > 0 ? String(record) : "",
    index,
    down: started && count > 0,
    onStartedElsewhere: () => setStarted(true),
    onEnded: (ended) => ended + 1 < count && setIndex(ended + 1),
  });
  const { playing, silent, stuck, lifted, position } = sound;

  const booth = useRef<HTMLElement>(null);
  useEffect(() => {
    const tick = () => booth.current?.style.setProperty("--song", position.current.toFixed(4));
    tick();
    const timer = setInterval(tick, 250);
    return () => clearInterval(timer);
  }, [index, playing, position]);

  const crate = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const list = crate.current;
    const item = list?.children[index] as HTMLElement | undefined;
    if (list && item) list.scrollTo?.({ left: item.offsetLeft - list.offsetLeft - 24, behavior: "smooth" });
  }, [index, record]);

  function play(next: number) {
    setIndex(next);
    setStarted(true);
  }

  function toggle() {
    if (!started) setStarted(true);
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }

  // Pressing the same verdict again takes it back. A song that does not fit makes way.
  async function answer(song: NextSong, pressed: "like" | "dislike") {
    const verdict = song.verdict === pressed ? null : pressed;
    const show = (value: Partial<NextSong>) => setSongs((list) => list?.map((s) => (s.spotify_id === song.spotify_id ? { ...s, ...value } : s)) ?? null);
    show({ verdict: verdict ?? "unrated" });
    if (verdict === "dislike" && index + 1 < count) setIndex(index + 1);
    if (!(await answering.run(() => api.answerNext(song.spotify_id, verdict)))) show({ verdict: song.verdict });
  }

  const song = songs?.[index];
  const current = page?.stations.find((s) => s.id === station);
  const state = [!songs && "is-loading", playing && "is-playing", silent && "is-waiting", stuck && "is-stuck"].filter(Boolean).join(" ");

  return (
    <>
      <Header />
      <main className="listen" aria-busy={!songs}>
        <div className="listen-title">
          <PageTitle kicker="NEXT" title="次に聴く曲" lead="まだ評価していない曲が続きます。ハートと×で、次の選び方が変わります。" />
        </div>

        {page && (page.stations.length > 0 || (page.gemini && page.spotify === "ok")) && (
          <div className="dial" role="group" aria-label="チャンネル">
            <button type="button" aria-pressed={station === null} onClick={() => tune(null)}>
              おまかせ
            </button>
            {page.stations.map((s) => (
              <button key={s.id} type="button" aria-pressed={station === s.id} onClick={() => tune(s.id)}>
                {s.label}
              </button>
            ))}
            {page.gemini && page.spotify === "ok" && (
              <button type="button" className="add" aria-label="Gemini でチャンネルを増やす" aria-expanded={asking} onClick={() => setAsking(!asking)}>
                +
              </button>
            )}
          </div>
        )}
        {asking && (
          <AskGemini
            onAdded={async () => {
              const { stations } = await api.next(station, ids(songs ?? []));
              setPage((p) => p && { ...p, stations });
            }}
          />
        )}

        {loading.error && (
          <p className="status" role="alert">
            {loading.error}
          </p>
        )}
        {songs?.length === 0 && (
          <div className="status">
            {station ? (
              <p>このチャンネルは聴き終わりました。</p>
            ) : (
              <Link className="link-button" href="/spotify">
                Spotify から曲を取り込む
              </Link>
            )}
          </div>
        )}

        {!loading.error && (!songs || song) && (
          <section ref={booth} className={`booth ${state}`} aria-label="いまの曲">
            <div className="sleeve" key={song?.spotify_id ?? "blank"}>
              <div className="disc" aria-hidden="true">
                <i />
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              {song?.image_url ? <img src={song.image_url} alt="" /> : <span className="blank" />}
            </div>

            <div className="about">
              {song && (
                <>
                  <p className="why">
                    {song.track_id === null && <b>NEW</b>}
                    {current?.hypothesis ?? song.reason}
                  </p>
                  <h2>
                    <a href={song.spotify_url} target="_blank" rel="noreferrer">
                      {song.title}
                    </a>
                  </h2>
                  <p className="by">{song.artists.join(", ")}</p>
                </>
              )}
              <div className="controls">
                <button type="button" className="cue" onClick={toggle} disabled={!sound.ready} aria-label={started && !lifted && !silent ? "停止" : "再生"}>
                  <span className="cue-icon" aria-hidden="true">
                    <i />
                    <i />
                  </span>
                </button>
                <button type="button" className="next" onClick={() => play(index + 1)} disabled={index + 1 >= count} aria-label="次へ">
                  <span aria-hidden="true" />
                </button>
                <button type="button" className="mark keep" disabled={!song} aria-label="好き" aria-pressed={song?.verdict === "like"} onClick={() => song && answer(song, "like")}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M12 20.5C5 15.4 2.8 12 2.8 8.7 2.8 5.9 5 3.8 7.6 3.8c1.8 0 3.4 1 4.4 2.6 1-1.6 2.6-2.6 4.4-2.6 2.6 0 4.8 2.1 4.8 4.9 0 3.3-2.2 6.7-9.2 11.8z" />
                  </svg>
                </button>
                <button type="button" className="mark drop" disabled={!song} aria-label="好きではない" aria-pressed={song?.verdict === "dislike"} onClick={() => song && answer(song, "dislike")}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M5 5l14 14M19 5L5 19" />
                  </svg>
                </button>
              </div>
              {answering.error && (
                <p className="form-error" role="alert">
                  {answering.error}
                </p>
              )}
              {sound.failed && <p className="form-error">Spotify のプレーヤーを読み込めませんでした。</p>}
              <div ref={sound.slot} className="liked-embed" hidden={sound.failed} />
              <p className="credit">{SPOTIFY_ATTRIBUTION}</p>
              {page?.spotify === "disconnected" && (
                <Link className="connect" href="/spotify">
                  Spotify をつないで、持っていない曲も聴く
                </Link>
              )}
              <p className="visually-hidden" role="status">
                {!songs ? "読み込み中" : playing && song ? `${song.title} を再生中` : ""}
              </p>
            </div>
          </section>
        )}

        {songs && songs.length > 1 && (
          <ol className="crate" ref={crate} aria-label="このあとの曲">
            {songs.map((s, i) => (
              <li key={s.spotify_id} className={s.verdict}>
                <button type="button" aria-current={i === index ? "true" : undefined} onClick={() => play(i)}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  {s.image_url ? <img src={s.image_url} alt="" loading="lazy" /> : <span className="blank" />}
                  <span className="name">{s.title}</span>
                  <span className="artist">{s.artists.join(", ")}</span>
                </button>
                <SpotifyLink url={s.spotify_url} title={s.title} />
              </li>
            ))}
          </ol>
        )}
      </main>
    </>
  );
}
