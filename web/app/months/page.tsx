"use client";

import dynamic from "next/dynamic";
import { type CSSProperties, type KeyboardEvent, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";

import Header from "@/components/Header";
import { PageTitle } from "@/components/Page";
import SpotifyLink from "@/components/SpotifyLink";
import StratumNote from "@/components/StratumNote";
import { api, type MonthDetail } from "@/lib/api";
import { CARDS, isLong, monthInYear, monthNumber, pageCount, recordsOf, yearsOf } from "@/lib/jukebox";
import { monthLabel, SPOTIFY_ATTRIBUTION } from "@/lib/labels";
import { spotifyUri } from "@/lib/songs";
import { useLoad, usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";

const Jukebox = dynamic(() => import("@/components/Jukebox"), { ssr: false });

function Cabinet({ month, children }: { month: string | null; children: ReactNode }) {
  return (
    <>
      <Header />
      <main className="jukebox">
        <div className="jukebox-title">
          <div>
            <PageTitle kicker="JUKEBOX" title="ジュークボックス" lead="評価した曲を月ごとに聴けます。月のボタンで盤を選び、曲の札を押すと再生します。" />
          </div>
          {month && <StratumNote month={month} />}
        </div>
        <div className="cabinet">{children}</div>
      </main>
    </>
  );
}

function Step({ back, label, disabled, onClick }: { back?: boolean; label: string; disabled: boolean; onClick: () => void }) {
  return (
    <button type="button" className={back ? "step back" : "step"} aria-label={label} disabled={disabled} onClick={onClick}>
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M9 5l7 7-7 7" />
      </svg>
    </button>
  );
}

type Song = MonthDetail["tracks"][number]["track"];

type CardState = "" | "on" | "on sounding" | "paused";

// Pressing a card plays its song on this page. Songs that are not on Spotify cannot be
// pressed; if Spotify's player does not load at all, the cards lead to Spotify instead.
function TitleCard({ song, no, state, link, onPress }: { song: Song; no: number; state: CardState; link: boolean; onPress: () => void }) {
  const inner = (
    <>
      <span className="no">
        <span className="no-text">{no}</span>
        <span className="eq" aria-hidden="true">
          <i />
          <i />
          <i />
        </span>
      </span>
      <span className={isLong(song.title) ? "name long" : "name"}>{song.title}</span>
      <span className="artist">{song.artists.join(", ")}</span>
    </>
  );
  if (!spotifyUri(song.spotify_url)) return <span className="card mute">{inner}</span>;
  if (link)
    return (
      <a className="card" href={song.spotify_url!} target="_blank" rel="noreferrer">
        {inner}
      </a>
    );
  return (
    <>
      <button type="button" className={`card ${state}`} aria-pressed={state.startsWith("on")} onClick={onPress}>
        {inner}
      </button>
      <SpotifyLink url={song.spotify_url} title={song.title} />
    </>
  );
}

export default function MonthsPage() {
  const { data: months, error } = useLoad(api.months);
  const reduced = usePrefersReducedMotion();
  const webgl = useWebGL();
  const [month, setMonth] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [detail, setDetail] = useState<MonthDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [track, setTrack] = useState<number | null>(null); // the song that was pressed last
  const wanted = useRef(""); // the month whose songs were asked for last
  const keys = useRef<HTMLDivElement>(null);

  const choose = useCallback((next: string) => {
    if (wanted.current === next) return;
    wanted.current = next;
    setMonth(next);
    setPage(0);
    setTrack(null);
    setDetail(null);
    setDetailError(null);
    api.month(next).then(
      (loaded) => wanted.current === next && setDetail(loaded),
      () => {
        if (wanted.current !== next) return;
        wanted.current = ""; // the same key tries again
        setDetailError("この月の曲目を読み込めませんでした。");
      },
    );
  }, []);

  const years = useMemo(() => yearsOf(months ?? []), [months]);
  const year = month?.slice(0, 4) ?? years.at(-1) ?? "";
  const records = useMemo(() => recordsOf(months ?? [], year), [months, year]);

  useEffect(() => {
    const latest = records.at(-1);
    if (latest && !month) choose(latest.month);
  }, [records, month, choose]);

  const shown = useMemo(() => records.map((m) => ({ key: m.month, month: monthNumber(m.month), year, songs: m.track_ids.length })), [records, year]);
  const chosen = records.findIndex((m) => m.month === month);

  const uris = useMemo(() => detail?.tracks.map((t) => spotifyUri(t.track.spotify_url)) ?? [], [detail]);
  const first = uris.findIndex((uri) => uri !== null);
  const index = track ?? Math.max(0, first);
  const sound = useNeedleSound({
    uris,
    record: detail && first >= 0 ? detail.summary.month : "",
    index,
    down: track !== null,
    onStartedElsewhere: () => setTrack(index),
    // On to the next song of the month; the cards turn with it, unless another page is being read.
    onEnded: (ended) => {
      const next = uris.findIndex((uri, i) => i > ended && uri !== null);
      if (next < 0) return;
      setTrack(next);
      if (page === Math.floor(ended / CARDS)) setPage(Math.floor(next / CARDS));
    },
  });
  const { playing, silent, stuck, lifted } = sound;

  function press(song: number) {
    if (song !== track) setTrack(song);
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }

  function cardState(song: number): CardState {
    if (song !== track) return "";
    if (lifted) return "paused";
    return playing ? "on sounding" : "on";
  }

  function turnYear(by: number) {
    const next = month && monthInYear(months ?? [], years[years.indexOf(year) + by] ?? "", month);
    if (next) choose(next);
  }

  function onKeyDown(event: KeyboardEvent) {
    const by = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
    const next = by && records[chosen + by];
    if (!next) return;
    event.preventDefault();
    choose(next.month);
    keys.current?.querySelector<HTMLButtonElement>(`[data-month="${next.month}"]`)?.focus();
  }

  const empty = months !== null && years.length === 0;
  const message = error ?? detailError ?? (empty ? "まだ評価がありません。" : null);
  const pages = pageCount(detail?.tracks.length ?? 0);
  const songs = detail?.tracks.slice(page * CARDS, (page + 1) * CARDS) ?? [];
  const fromSpotify = detail?.tracks.some((t) => t.track.metadata_source === "spotify");

  return (
    <Cabinet month={month}>
      <div className="cabinet-window">
        {webgl && chosen >= 0 && <Jukebox key={year} records={shown} chosen={chosen} still={reduced} onPick={choose} />}
        {!webgl && chosen >= 0 && <span className="flat-record">{shown[chosen].month}</span>}
      </div>

      <div className="cabinet-panel" aria-busy={!message && !detail}>
        <h2 className="visually-hidden" aria-live="polite">
          {detail && month && `${monthLabel(month)}の曲目 ${detail.tracks.length}曲`}
        </h2>
        <p className="visually-hidden" role="status">
          {!message && !detail && "読み込み中"}
          {playing && track !== null && `${detail?.tracks[track]?.track.title} を再生中`}
        </p>
        {message ? (
          <p className="message" role={empty ? undefined : "alert"}>{message}</p>
        ) : (
          <ol className="cards" key={`${month} ${page} ${detail ? "" : "loading"}`}>
            {Array.from({ length: CARDS }, (_, i) => (
              <li key={i} style={{ "--i": i } as CSSProperties} className={songs[i] ? undefined : "vacant"} aria-hidden={songs[i] ? undefined : true}>
                {songs[i] && (
                  <TitleCard
                    song={songs[i].track}
                    no={page * CARDS + i + 1}
                    state={cardState(page * CARDS + i)}
                    link={sound.failed}
                    onPress={() => press(page * CARDS + i)}
                  />
                )}
              </li>
            ))}
          </ol>
        )}
        {pages > 1 && (
          <div className="pager">
            <Step back label="前の曲目" disabled={page === 0} onClick={() => setPage(page - 1)} />
            <Step label="次の曲目" disabled={page === pages - 1} onClick={() => setPage(page + 1)} />
          </div>
        )}
      </div>

      <div className="cabinet-keys" role="group" aria-label="月" ref={keys} onKeyDown={onKeyDown}>
        {Array.from({ length: 12 }, (_, i) => {
          const record = records.find((m) => monthNumber(m.month) === i + 1);
          return (
            <button
              key={i}
              type="button"
              className="key"
              data-month={record?.month}
              aria-label={`${i + 1}月`}
              aria-pressed={record !== undefined && record.month === month}
              disabled={!record}
              onClick={() => record && choose(record.month)}
            >
              <span>{i + 1}</span>
            </button>
          );
        })}
      </div>

      <div className="cabinet-base">
        {years.length > 1 && (
          <div className="cabinet-year" role="group" aria-label="年">
            <Step back label="前の年" disabled={year === years[0]} onClick={() => turnYear(-1)} />
            <span aria-live="polite">{year}</span>
            <Step label="次の年" disabled={year === years.at(-1)} onClick={() => turnYear(1)} />
          </div>
        )}
        <div className={["cabinet-player", stuck && "is-stuck", (first < 0 || sound.failed) && "off"].filter(Boolean).join(" ")}>
          <div ref={sound.slot} className="liked-embed" />
        </div>
        {fromSpotify && <footer className="cabinet-credit">{SPOTIFY_ATTRIBUTION}</footer>}
      </div>
    </Cabinet>
  );
}
