"use client";

import dynamic from "next/dynamic";
import { type CSSProperties, type KeyboardEvent, type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";

import Header from "@/components/Header";
import { api, type MonthDetail } from "@/lib/api";
import { CARDS, isLong, monthInYear, monthNumber, pageCount, recordsOf, yearsOf } from "@/lib/jukebox";
import { monthLabel, SPOTIFY_ATTRIBUTION } from "@/lib/labels";
import { useLoad, usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";

const Jukebox = dynamic(() => import("@/components/Jukebox"), { ssr: false });

function Cabinet({ children }: { children: ReactNode }) {
  return (
    <>
      <Header />
      <main className="jukebox">
        <h1 className="visually-hidden">ジュークボックス</h1>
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

function TitleCard({ song, no }: { song: Song; no: number }) {
  const inner = (
    <>
      <span className="no">{no}</span>
      <span className={isLong(song.title) ? "name long" : "name"}>{song.title}</span>
      <span className="artist">{song.artists.join(", ")}</span>
    </>
  );
  return song.spotify_url ? (
    <a className="card" href={song.spotify_url} target="_blank" rel="noreferrer">
      {inner}
    </a>
  ) : (
    <span className="card">{inner}</span>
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
  const wanted = useRef(""); // the month whose songs were asked for last
  const keys = useRef<HTMLDivElement>(null);

  const choose = useCallback((next: string) => {
    if (wanted.current === next) return;
    wanted.current = next;
    setMonth(next);
    setPage(0);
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
    <Cabinet>
      <div className="cabinet-window">
        {webgl && chosen >= 0 && <Jukebox key={year} records={shown} chosen={chosen} still={reduced} onPick={choose} />}
        {!webgl && chosen >= 0 && <span className="flat-record">{shown[chosen].month}</span>}
      </div>

      <div className="cabinet-panel" aria-busy={!message && !detail}>
        <h2 className="visually-hidden" aria-live="polite">
          {detail && month && `${monthLabel(month)}の曲目 ${detail.tracks.length}曲`}
        </h2>
        {message ? (
          <p role={empty ? undefined : "alert"}>{message}</p>
        ) : (
          <ol className="cards" key={`${month} ${page} ${detail ? "" : "loading"}`}>
            {Array.from({ length: CARDS }, (_, i) => (
              <li key={i} style={{ "--i": i } as CSSProperties} className={songs[i] ? undefined : "vacant"} aria-hidden={songs[i] ? undefined : true}>
                {songs[i] && <TitleCard song={songs[i].track} no={page * CARDS + i + 1} />}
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

      {years.length > 1 && (
        <div className="cabinet-year" role="group" aria-label="年">
          <Step back label="前の年" disabled={year === years[0]} onClick={() => turnYear(-1)} />
          <span aria-live="polite">{year}</span>
          <Step label="次の年" disabled={year === years.at(-1)} onClick={() => turnYear(1)} />
        </div>
      )}
      {fromSpotify && <footer className="cabinet-credit">{SPOTIFY_ATTRIBUTION}</footer>}
    </Cabinet>
  );
}
