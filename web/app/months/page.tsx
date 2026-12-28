"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import Page from "@/components/Page";
import type { JukeboxState } from "@/components/Jukebox";
import { api, type MonthDetail, type MonthlyTaste } from "@/lib/api";
import { rackWindow } from "@/lib/jukebox";
import { labelColor, SPOTIFY_ATTRIBUTION, VERDICT_LABELS } from "@/lib/labels";
import { monthLabel, pct } from "@/lib/tracklist";
import { useLoad, usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";

const Jukebox = dynamic(() => import("@/components/Jukebox"), { ssr: false });

const LIFT_MS = 900;

function defaultMonth(months: MonthlyTaste[]): number {
  for (let i = months.length - 1; i >= 0; i--) if (months[i].like_rate.n > 0) return i;
  return months.length - 1;
}

export default function MonthsPage() {
  const { data: months, error } = useLoad(api.months);
  const reduced = usePrefersReducedMotion();
  const webgl = useWebGL();
  const [selected, setSelected] = useState(-1);
  const [detail, setDetail] = useState<MonthDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const state = useRef<JukeboxState>({ chosen: -1, stage: "rack", instant: false });
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const choose = useCallback(
    (index: number) => {
      if (!months || index < 0 || index >= months.length) return;
      setSelected(index);
      setDetail(null);
      setDetailError(null);
      const window_ = rackWindow(months.length, index);
      state.current = { chosen: index - window_.start, stage: reduced ? "playing" : "lifted", instant: reduced };
      clearTimeout(timer.current);
      const month = months[index];
      const play = () => {
        state.current = { ...state.current, stage: "playing" };
        if (month.like_rate.n === 0) return;
        api
          .month(month.month)
          .then(setDetail)
          .catch(() => setDetailError("この月の曲目を読み込めませんでした。"));
      };
      if (reduced) play();
      else timer.current = setTimeout(play, LIFT_MS);
    },
    [months, reduced],
  );

  useEffect(() => {
    if (months && months.length > 0 && selected < 0) choose(defaultMonth(months));
  }, [months, selected, choose]);

  useEffect(() => () => clearTimeout(timer.current), []);

  const scale = useMemo(() => {
    const rates = (months ?? []).map((m) => m.like_rate.rate).filter((r): r is number => r !== null);
    return { min: Math.min(...rates), max: Math.max(...rates) };
  }, [months]);

  if (error) return <Page kicker="LINER NOTES · JUKEBOX" title="月ごとの盤"><p className="status" role="alert">{error}</p></Page>;
  if (!months) return <Page kicker="LINER NOTES · JUKEBOX" title="月ごとの盤"><p className="status">読み込み中…</p></Page>;
  if (months.length === 0)
    return (
      <Page kicker="LINER NOTES · JUKEBOX" title="月ごとの盤">
        <p className="status">まだ評価がありません。評価すると、評価した月ごとに盤が並びます。</p>
      </Page>
    );

  const window_ = rackWindow(months.length, Math.max(0, selected));
  const shown = months.slice(window_.start, window_.end);
  const current = selected >= 0 ? months[selected] : null;

  return (
    <Page
      kicker="LINER NOTES · JUKEBOX"
      title="月ごとの盤を、選んでかける。"
      lead="ラベルの赤が濃いほど、その月に初めて評価した曲の好き率が高い月です。盤をクリックするか、下の月を選んでください。"
      footer={detail && detail.tracks.some((t) => t.track.metadata_source === "spotify") ? SPOTIFY_ATTRIBUTION : undefined}
    >
      <section className="jukebox">
        <div className="jukebox-deck" onKeyDown={(e) => {
          if (e.key === "ArrowLeft") choose(selected - 1);
          if (e.key === "ArrowRight") choose(selected + 1);
        }}>
          {webgl ? (
            <Jukebox
              records={shown.map((m) => ({ key: m.month, label: labelColor(m.like_rate.rate, scale.min, scale.max) }))}
              state={state}
              onPick={(slot) => choose(window_.start + slot)}
            />
          ) : (
            <p className="no-webgl">このブラウザでは3D表示が使えないため、月の一覧だけを表示しています。</p>
          )}
          {current && (
            <div className="note-card jukebox-card" aria-live="polite">
              <p className="note-title">
                {monthLabel(current.month)}の盤 好き率 {pct(current.like_rate.rate)}
              </p>
              <p>
                n={current.like_rate.n}
                {current.like_rate.ci_low !== null && `・95%区間 ${pct(current.like_rate.ci_low)}〜${pct(current.like_rate.ci_high)}`}
              </p>
              <p>
                好き {current.n_like}・普通 {current.n_neutral}・好きではない {current.n_dislike}
              </p>
            </div>
          )}
        </div>
        <div className="month-picker" role="listbox" aria-label="月" tabIndex={0} onKeyDown={(e) => {
          if (e.key === "ArrowLeft") choose(selected - 1);
          if (e.key === "ArrowRight") choose(selected + 1);
        }}>
          {months.map((m, i) => (
            <button
              key={m.month}
              type="button"
              role="option"
              aria-selected={i === selected}
              className={i === selected ? "month on" : "month"}
              onClick={() => choose(i)}
            >
              <span className="swatch" style={{ background: labelColor(m.like_rate.rate, scale.min, scale.max) }} />
              <span>{Number(m.month.slice(5))}月</span>
              <span className="small">{m.month.slice(0, 4)}</span>
            </button>
          ))}
        </div>
      </section>

      {current && (
        <section className="month-tracks">
          <h2 className="section-title">
            {monthLabel(current.month)}の曲目
          </h2>
          {current.like_rate.n === 0 && <p className="meta">この月に初めて評価した曲はありません。</p>}
          {detailError && <p className="form-error">{detailError}</p>}
          {current.like_rate.n > 0 && !detail && !detailError && <p className="meta">盤をのせています…</p>}
          {detail && (
            <ol className="tracklist">
              {detail.tracks.map(({ track, verdict_then }, i) => (
                <li key={track.id}>
                  <span className="no">{String(i + 1).padStart(2, "0")}</span>
                  <span className="name">
                    {track.spotify_url ? (
                      <a href={track.spotify_url} target="_blank" rel="noreferrer">
                        {track.title}
                      </a>
                    ) : (
                      track.title
                    )}
                    <span className="meta small"> {track.artists.join(", ")}</span>
                  </span>
                  <span className="value">
                    {VERDICT_LABELS[verdict_then]}
                    {track.score !== null && ` ★${track.score}`}
                    {track.verdict !== verdict_then && <span className="meta small">（今は{VERDICT_LABELS[track.verdict]}）</span>}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
    </Page>
  );
}
