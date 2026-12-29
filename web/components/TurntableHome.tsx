"use client";

import gsap from "gsap";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, type Verdict } from "@/lib/api";
import { deckAt, grooveOf } from "@/lib/deck";
import { bandAt } from "@/lib/geometry";
import { VERDICT_LABELS } from "@/lib/labels";
import type { Track } from "@/lib/songs";
import { useAction, usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";
import type { TurntableMotion } from "./Turntable";

const Turntable = dynamic(() => import("./Turntable"), { ssr: false });

const LANDING_S = 2.4; // from the rest to the first groove
const MOVE_S = 0.7; // from one song to another

const CHOICES: Verdict[] = ["like", "neutral", "dislike"];

export default function TurntableHome({ day, tracks }: { day: string; tracks: Track[] }) {
  const section = useRef<HTMLElement>(null);
  const count = tracks.length;
  const uris = useMemo(() => tracks.map((t) => t.uri), [tracks]);
  // The verdict given on this record, per track; null while the song waits for one.
  const [verdicts, setVerdicts] = useState<(Verdict | null)[]>(() => tracks.map((t) => (t.answered ? t.track.verdict : null)));
  const done = !verdicts.includes(null);
  const saving = useAction();
  const needle = useRef({ landing: 0, groove: grooveOf(0, count) });
  const motion = useRef<TurntableMotion>({ deck: deckAt(0, 0), song: 0 });
  const [active, setActive] = useState(-1); // the song under the needle, -1 = arm on its rest
  const webgl = useWebGL();
  const reduced = usePrefersReducedMotion();

  // Puts the needle on a song: down from the rest the first time, across the record after that.
  const select = useCallback(
    (index: number) => {
      const at = needle.current;
      const groove = grooveOf(index, count);
      const down = at.landing === 1;
      gsap.killTweensOf(at);
      motion.current.song = 0;
      // In a background tab nothing animates, but the record should play on.
      if (reduced || document.hidden) {
        Object.assign(at, { landing: 1, groove });
        motion.current.deck = deckAt(1, groove);
        return setActive(index);
      }
      if (down) setActive(index);
      gsap.to(at, {
        landing: 1,
        groove,
        duration: down ? MOVE_S : LANDING_S * (1 - at.landing),
        ease: down ? "power2.inOut" : "none",
        onUpdate() {
          const deck = deckAt(at.landing, at.groove);
          if (down) deck.lift = Math.sin(this.progress() * Math.PI) * 0.5; // up, across, down
          motion.current.deck = deck;
        },
        onComplete: () => setActive(index),
      });
    },
    [count, reduced],
  );
  useEffect(() => {
    const at = needle.current;
    return () => gsap.killTweensOf(at);
  }, []);

  // The record starts by itself with the song at the top of the list, once the player is on
  // screen, unless something was chosen before that.
  const begin = useCallback(() => {
    if (needle.current.landing === 0) select(0);
  }, [select]);
  useEffect(() => {
    if (!webgl) begin();
  }, [webgl, begin]);

  // A song played to its end is followed by the next one; the needle stays up after the last.
  const sound = useNeedleSound({
    uris,
    index: active,
    onStartedElsewhere: select,
    onEnded: (index) => {
      if (index + 1 < count) select(index + 1);
    },
  });
  const { playing, silent, held, stuck, lifted, position } = sound;

  // One tap rates the song under the needle; the song plays on.
  async function rate(verdict: Verdict) {
    const index = active;
    const before = verdicts[index];
    const put = (value: Verdict | null) => setVerdicts((all) => all.map((v, i) => (i === index ? value : v)));
    put(verdict);
    if (!(await saving.run(() => api.answerDaily(tracks[index].track.id, verdict)))) put(before);
  }

  // The song's own progress moves the needle within its track and fills the line under it.
  useEffect(() => {
    const element = section.current;
    if (!element) return;
    const tick = () => {
      motion.current.song = playing || lifted ? position.current : 0;
      element.style.setProperty("--song", motion.current.song.toFixed(4));
    };
    tick();
    const timer = setInterval(tick, 250);
    return () => clearInterval(timer);
  }, [playing, lifted, position]);

  // One control, three gestures: the round button, the tonearm and the grooves.
  function toggle() {
    if (active < 0) select(0);
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }
  function onRecord(radius: number) {
    if (active < 0) return toggle();
    const target = bandAt(radius, count);
    if (target === active) toggle();
    else select(target);
  }

  const current = active >= 0 ? tracks[active] : null;
  const down = active >= 0 && !lifted;
  const stateClass = [playing && "is-playing", silent && "is-waiting", stuck && "is-stuck"].filter(Boolean).join(" ");
  const date = day.replaceAll("-", ".");

  return (
    <section ref={section} className={`turntable-home ${stateClass}`} aria-label="今日の盤">
      <div className="turntable-stage">
        <div className="deck">
          {current && (
            <p key={current.no} className="deck-figure" aria-hidden="true">
              {current.no}
            </p>
          )}
          {webgl ? (
            <Turntable
              motion={motion}
              count={count}
              caption={date}
              playing={playing}
              lifted={lifted || held}
              waiting={silent}
              still={reduced}
              onRecord={onRecord}
              onArm={toggle}
              onReady={begin}
            />
          ) : (
            <p className="no-webgl">このブラウザでは3D表示が使えないため、曲目だけを表示しています。</p>
          )}
          {/* The browser waits for a tap. Any tap on the page will do; this shows that one is needed. */}
          {silent && !stuck && <button type="button" className="tap-to-play" aria-label="音を出す" />}
        </div>

        <div className="sleeve-title">
          <p className="kicker">TODAY’S RECORD · {date}</p>
          <h1>
            {done ? "今日の盤は、" : "今日の盤に、"}
            <br />
            {done ? "聴き終わり。" : "針を落とす。"}
          </h1>
        </div>

        <div className="transport">
          <button type="button" className="cue" onClick={toggle} disabled={!sound.ready} aria-label={down && !silent ? "針を上げて停止" : "針を落として再生"}>
            <span className="cue-icon" aria-hidden="true">
              <i />
              <i />
            </span>
          </button>
          <div ref={sound.slot} className="liked-embed" />
          <button type="button" className="next" onClick={() => select(active + 1)} disabled={active < 0 || active === count - 1}>
            <span aria-hidden="true" />
            次へ
          </button>
          <div className="verdicts" role="group" aria-label={current ? `${current.track.title} の評価` : "評価"}>
            {CHOICES.map((v) => (
              <button key={v} type="button" className={v} disabled={!current} aria-pressed={current !== null && verdicts[active] === v} onClick={() => rate(v)}>
                {VERDICT_LABELS[v]}
              </button>
            ))}
          </div>
          {sound.failed && <p className="form-error">Spotify のプレーヤーを読み込めませんでした。</p>}
          {saving.error && <p className="form-error" role="alert">{saving.error}</p>}
          <p className="visually-hidden" role="status">
            {playing && current ? `${current.no} ${current.track.title} を再生中` : ""}
          </p>
        </div>

        <ol className="songs" aria-label="曲目">
          {tracks.map((t, i) => {
            const verdict = verdicts[i];
            return (
              <li key={t.no}>
                <button type="button" className={i === active ? "track current" : "track"} onClick={() => select(i)} aria-current={i === active ? "true" : undefined}>
                  <span className="no">
                    <span className="no-text">{t.no}</span>
                    <span className="eq" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </span>
                  </span>
                  <span className="name">
                    {t.track.title}
                    <span className="artist"> {t.track.artists.join(", ")}</span>
                  </span>
                  <span className="dots" aria-hidden="true" />
                  {verdict ? <span className={`mark ${verdict}`}>{VERDICT_LABELS[verdict]}</span> : <span className="theme">{t.label}</span>}
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
