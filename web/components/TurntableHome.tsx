"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import dynamic from "next/dynamic";
import { type CSSProperties, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { api, type Verdict } from "@/lib/api";
import { deckAt, deckLength, progressForTrack } from "@/lib/deck";
import { bandAt } from "@/lib/geometry";
import { VERDICT_LABELS } from "@/lib/labels";
import { nextUnanswered, type Track } from "@/lib/songs";
import { useAction, usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";
import type { TurntableMotion } from "./Turntable";

const Turntable = dynamic(() => import("./Turntable"), { ssr: false });

// Scroll length per track, in viewport heights. Below one page, so a single Page Down
// brings the needle down.
const VH_PER_TRACK = 0.8;
const STAMP_MS = 800; // time to see the stamp before the needle leaves a song that was not liked

const CHOICES: Verdict[] = ["like", "neutral", "dislike"];

export default function TurntableHome({ day, tracks }: { day: string; tracks: Track[] }) {
  const section = useRef<HTMLElement>(null);
  const sides = useMemo(() => ({ a: tracks.filter((t) => t.side === "A").length, b: tracks.filter((t) => t.side === "B").length }), [tracks]);
  const uris = useMemo(() => tracks.map((t) => t.uri), [tracks]);
  // The verdict given on this record, per track; null while the song waits for one.
  const [verdicts, setVerdicts] = useState<(Verdict | null)[]>(() => tracks.map((t) => (t.answered ? t.track.verdict : null)));
  const answered = verdicts.map((v) => v !== null);
  const done = !answered.includes(false);
  const saving = useAction();
  const motion = useRef<TurntableMotion>({ deck: deckAt(0, sides), song: 0 });
  const head = useRef({ progress: 0 });
  const [active, setActive] = useState(-1);
  const [touched, setTouched] = useState(false); // the needle has set off
  const webgl = useWebGL();
  const reduced = usePrefersReducedMotion();

  const show = useCallback(
    (progress: number) => {
      const deck = deckAt(progress, sides);
      motion.current.deck = deck;
      setActive(deck.index);
      setTouched(deck.tilt > 0.03);
    },
    [sides],
  );

  // The needle follows the scroll with a little inertia, and the sound follows the needle.
  useLayoutEffect(() => {
    if (reduced || !section.current) return;
    gsap.registerPlugin(ScrollTrigger);
    const needle = head.current;
    const trigger = ScrollTrigger.create({
      trigger: section.current,
      start: "top top",
      end: "bottom bottom",
      onUpdate: (self) => {
        gsap.to(needle, { progress: self.progress, duration: 0.7, ease: "power3.out", overwrite: true, onUpdate: () => show(needle.progress) });
      },
    });
    needle.progress = trigger.progress;
    show(needle.progress);
    return () => {
      gsap.killTweensOf(needle);
      trigger.kill();
    };
  }, [reduced, show]);

  const select = useCallback(
    (index: number) => {
      const progress = progressForTrack(index, sides);
      // Reduced motion: no scroll animation. The needle goes straight to the chosen track.
      if (reduced || !section.current) return show(progress);
      const scrollable = section.current.offsetHeight - window.innerHeight;
      const top = section.current.offsetTop + scrollable * progress;
      if (!document.hidden) return window.scrollTo({ top, behavior: "smooth" });
      // In a background tab nothing animates, but the record should play on.
      gsap.killTweensOf(head.current);
      head.current.progress = progress;
      window.scrollTo({ top, behavior: "instant" });
      show(progress);
    },
    [reduced, show, sides],
  );

  const sound = useNeedleSound({ uris, index: active, onStartedElsewhere: select, onEnded: playOn });
  const { playing, silent, held, stuck, lifted, position } = sound;

  // A song played to its end: on to the next one that still waits, or simply the next one
  // on a finished record. The needle stays up after the last.
  function playOn(index: number) {
    const next = done ? index + 1 : answered.indexOf(false, index + 1);
    if (next > 0 && next < tracks.length) select(next);
  }

  // One tap rates the song under the needle. A liked song plays on to its end; otherwise
  // the needle moves to the next song that waits.
  const leaving = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => clearTimeout(leaving.current), [active]);
  useEffect(() => () => clearTimeout(leaving.current), []);

  async function rate(verdict: Verdict) {
    const index = active;
    const before = verdicts[index];
    const put = (value: Verdict | null) => setVerdicts((all) => all.map((v, i) => (i === index ? value : v)));
    put(verdict);
    clearTimeout(leaving.current);
    if (verdict !== "like") {
      const next = nextUnanswered(answered.map((a, i) => a || i === index), index);
      leaving.current = setTimeout(() => (next >= 0 ? select(next) : sound.pause()), STAMP_MS);
    }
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
    if (active < 0) select(Math.max(0, answered.indexOf(false)));
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }
  function onRecord(radius: number) {
    const { side } = motion.current.deck;
    const offset = side === "A" ? 0 : sides.a;
    if (active < 0) return toggle();
    const target = offset + bandAt(radius, side === "A" ? sides.a : sides.b);
    if (target === active) toggle();
    else select(target);
  }

  const current = active >= 0 ? tracks[active] : null;
  const down = active >= 0 && !lifted;
  const height = reduced ? undefined : `${Math.round(100 + deckLength(sides) * VH_PER_TRACK * 100)}vh`;
  const stateClass = [playing && "is-playing", silent && "is-waiting", stuck && "is-stuck", !touched && "is-parked", current?.side === "B" && "is-side-b"].filter(Boolean).join(" ");
  const date = day.replaceAll("-", ".");

  return (
    <section ref={section} className={`turntable-scroll ${stateClass}`} style={{ height }} aria-label="今日の盤">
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
              sides={sides}
              caption={date}
              playing={playing}
              lifted={lifted || held}
              inviting={!touched}
              waiting={silent}
              still={reduced}
              onRecord={onRecord}
              onArm={toggle}
            />
          ) : (
            <p className="no-webgl">このブラウザでは3D表示が使えないため、曲目だけを表示しています。</p>
          )}
          {/* The browser waits for a tap. Any tap on the page will do; this shows that one is needed. */}
          {silent && !stuck && <button type="button" className="tap-to-play" aria-label="音を出す" />}
          {!reduced && (
            <span className="scroll-cue" aria-hidden="true">
              <i />
            </span>
          )}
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
          <button type="button" className="skip" onClick={() => select(active + 1)} disabled={!sound.ready || active < 0 || active === tracks.length - 1} aria-label="次の曲">
            <span aria-hidden="true" />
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

        <div className="sides">
          {(["A", "B"] as const).map(
            (side) =>
              sides[side === "A" ? "a" : "b"] > 0 && (
                <div key={side} className={`side side-${side.toLowerCase()}`}>
                  <h2>SIDE {side}</h2>
                  <ol>
                    {tracks.map((t, i) => {
                      const verdict = verdicts[i];
                      return t.side !== side ? null : (
                        <li key={t.no} style={{ "--i": i } as CSSProperties}>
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
              ),
          )}
        </div>
      </div>
    </section>
  );
}
