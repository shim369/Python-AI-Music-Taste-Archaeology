"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import dynamic from "next/dynamic";
import Link from "next/link";
import { type CSSProperties, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import type { TrackSummary } from "@/lib/api";
import { deckAt, deckLength, progressForTrack } from "@/lib/deck";
import { bandAt } from "@/lib/geometry";
import { songsForTracks } from "@/lib/songs";
import type { Track } from "@/lib/tracklist";
import { usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";
import type { TurntableMotion } from "./Turntable";

const Turntable = dynamic(() => import("./Turntable"), { ssr: false });

// Scroll length per track, in viewport heights. Below one page, so a single Page Down
// brings the needle down.
const VH_PER_TRACK = 0.8;

export default function TurntableHome({ tracks, liked, unrated }: { tracks: Track[]; liked: TrackSummary[]; unrated: TrackSummary[] }) {
  const section = useRef<HTMLElement>(null);
  const sides = useMemo(() => ({ a: tracks.filter((t) => t.side === "A").length, b: tracks.filter((t) => t.side === "B").length }), [tracks]);
  const [songs] = useState(() => songsForTracks(tracks, liked, unrated));
  const motion = useRef<TurntableMotion>({ deck: deckAt(0, sides), song: 0 });
  const [active, setActive] = useState(-1);
  const [touched, setTouched] = useState(false); // the needle has set off
  const webgl = useWebGL();
  const reduced = usePrefersReducedMotion();
  const count = tracks.length;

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
    if (reduced || !section.current || count === 0) return;
    gsap.registerPlugin(ScrollTrigger);
    const head = { progress: 0 };
    const trigger = ScrollTrigger.create({
      trigger: section.current,
      start: "top top",
      end: "bottom bottom",
      onUpdate: (self) => {
        gsap.to(head, { progress: self.progress, duration: 0.7, ease: "power3.out", overwrite: true, onUpdate: () => show(head.progress) });
      },
    });
    head.progress = trigger.progress;
    show(head.progress);
    return () => {
      gsap.killTweensOf(head);
      trigger.kill();
    };
  }, [reduced, count, show]);

  const select = useCallback(
    (index: number) => {
      const progress = progressForTrack(index, sides);
      // Reduced motion: no scroll animation. The needle goes straight to the chosen track.
      if (reduced || !section.current) return show(progress);
      const scrollable = section.current.offsetHeight - window.innerHeight;
      window.scrollTo({ top: section.current.offsetTop + scrollable * progress, behavior: "smooth" });
    },
    [reduced, show, sides],
  );

  const sound = useNeedleSound({ songs, index: active, onStartedElsewhere: select });
  const { playing, silent, stuck, lifted, position } = sound;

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
  const firstPlayable = Math.max(0, songs.findIndex((s) => s.length > 0));
  function toggle() {
    if (active < 0) select(firstPlayable);
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }
  function onRecord(radius: number) {
    const { side } = motion.current.deck;
    const offset = side === "A" ? 0 : sides.a;
    const target = active < 0 ? (side === "A" ? firstPlayable : offset) : offset + bandAt(radius, side === "A" ? sides.a : sides.b);
    if (target === active) toggle();
    else select(target);
  }

  const current = active >= 0 ? tracks[active] : null;
  const down = active >= 0 && !lifted;
  const height = reduced ? undefined : `${Math.round(100 + deckLength(sides) * VH_PER_TRACK * 100)}vh`;
  const stateClass = [playing && "is-playing", silent && "is-waiting", stuck && "is-stuck", !touched && "is-parked", current?.side === "B" && "is-side-b"].filter(Boolean).join(" ");

  return (
    <section ref={section} className={`turntable-scroll ${stateClass}`} style={{ height }} aria-label="ターンテーブル">
      <div className="turntable-stage">
        <div className="deck">
          {current && (
            <p key={current.no} className="deck-figure" aria-hidden="true">
              {current.value}
            </p>
          )}
          {webgl ? (
            <Turntable
              motion={motion}
              sides={sides}
              playing={playing}
              lifted={lifted}
              inviting={!touched}
              waiting={silent}
              still={reduced}
              onRecord={onRecord}
              onArm={toggle}
            />
          ) : (
            <p className="no-webgl">このブラウザでは3D表示が使えないため、曲目だけを表示しています。</p>
          )}
          {!reduced && (
            <span className="scroll-cue" aria-hidden="true">
              <i />
            </span>
          )}
        </div>

        <div className="sleeve-title">
          <p className="kicker">LINER NOTES · TURNTABLE</p>
          <h1>
            針を落とすと、
            <br />
            好みが鳴りはじめる。
          </h1>
        </div>

        {sound.available ? (
          <div className="transport">
            <button type="button" className="cue" onClick={toggle} disabled={!sound.ready} aria-label={down && !silent ? "針を上げて停止" : "針を落として再生"}>
              <span className="cue-icon" aria-hidden="true">
                <i />
                <i />
              </span>
            </button>
            <div ref={sound.slot} className="liked-embed" />
            {songs.some((s) => s.length > 1) && (
              <button type="button" className="skip" onClick={sound.next} disabled={!sound.ready || active < 0} aria-label="次の曲">
                <span aria-hidden="true" />
              </button>
            )}
            {sound.failed && <p className="form-error">Spotify のプレーヤーを読み込めませんでした。</p>}
            <p className="visually-hidden" role="status">
              {playing && current && sound.song ? `${current.no} ${current.title}: ${sound.song.title} を再生中` : ""}
            </p>
          </div>
        ) : (
          <p className="transport meta small">
            「好き」と評価した Spotify の曲がまだありません。<Link href="/queue">評価する</Link>
          </p>
        )}

        <div className="sides">
          {(["A", "B"] as const).map(
            (side) =>
              sides[side === "A" ? "a" : "b"] > 0 && (
                <div key={side} className={`side side-${side.toLowerCase()}`}>
                  <h2>SIDE {side}</h2>
                  <ol>
                    {tracks.map((t, i) =>
                      t.side !== side ? null : (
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
                            <span className="name">{t.title}</span>
                            <span className="dots" aria-hidden="true" />
                            <span className="value">{t.value}</span>
                          </button>
                        </li>
                      ),
                    )}
                  </ol>
                </div>
              ),
          )}
        </div>
      </div>
    </section>
  );
}
