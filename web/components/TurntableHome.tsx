"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import dynamic from "next/dynamic";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { playhead, progressForTrack, type Track } from "@/lib/tracklist";
import type { TurntableMotion } from "./Turntable";

const Turntable = dynamic(() => import("./Turntable"), { ssr: false });

// Scroll length per track, in viewport heights.
const VH_PER_TRACK = 0.9;

function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReduced(query.matches);
    const onChange = () => setReduced(query.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);
  return reduced;
}

function hasWebGL(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

export default function TurntableHome({ tracks }: { tracks: Track[] }) {
  const section = useRef<HTMLElement>(null);
  const motion = useRef<TurntableMotion>({ dropped: 0, play: 0, side: "A" });
  const [active, setActive] = useState(-1);
  const [webgl, setWebgl] = useState(true);
  const reduced = usePrefersReducedMotion();
  const count = tracks.length;

  useEffect(() => setWebgl(hasWebGL()), []);

  // Reduced motion: no scroll animation. The needle sits on the chosen track.
  useEffect(() => {
    if (!reduced) return;
    const index = active < 0 ? 0 : active;
    setActive(index);
    motion.current = { dropped: 1, play: (index + 0.5) / count, side: tracks[index]?.side ?? "A" };
  }, [reduced, active, count, tracks]);

  useLayoutEffect(() => {
    if (reduced || !section.current || count === 0) return;
    gsap.registerPlugin(ScrollTrigger);
    const trigger = ScrollTrigger.create({
      trigger: section.current,
      start: "top top",
      end: "bottom bottom",
      scrub: 0.6,
      onUpdate: (self) => {
        const head = playhead(self.progress, count);
        motion.current.dropped = head.dropped;
        motion.current.play = head.play;
        motion.current.side = head.index >= 0 ? tracks[head.index].side : "A";
        setActive(head.index);
      },
    });
    return () => trigger.kill();
  }, [reduced, count, tracks]);

  function select(index: number) {
    if (reduced || !section.current) {
      setActive(index);
      return;
    }
    const top = section.current.offsetTop;
    const scrollable = section.current.offsetHeight - window.innerHeight;
    window.scrollTo({ top: top + scrollable * progressForTrack(index, count), behavior: "smooth" });
  }

  const current = active >= 0 ? tracks[active] : null;
  const sides = (["A", "B"] as const).filter((side) => tracks.some((t) => t.side === side));
  const height = reduced ? undefined : `${100 + (count + 1) * VH_PER_TRACK * 100}vh`;

  return (
    <section ref={section} className="turntable-scroll" style={{ height }} aria-label="ターンテーブル">
      <div className="turntable-stage">
        <div className="liner">
          <p className="kicker">LINER NOTES · TURNTABLE</p>
          <h1>
            針を落とすと、
            <br />
            好みが鳴りはじめる。
          </h1>
          <p className="lead">{reduced ? "曲目を選ぶと、針がその溝へ移ります。" : "スクロールで盤が回り、針が内側へ進むたびに次の曲目へ。"}</p>
          {sides.map((side) => (
            <div key={side} className="side">
              <h2 className={side === "B" ? "side-b" : undefined}>SIDE {side}</h2>
              <ol>
                {tracks.map((t, i) =>
                  t.side !== side ? null : (
                    <li key={t.no}>
                      <button type="button" className={i === active ? "track current" : "track"} onClick={() => select(i)} aria-current={i === active ? "true" : undefined}>
                        <span className="no">{i === active ? "▶" : t.no}</span>
                        <span className="name">{t.title}</span>
                        <span className="dots" aria-hidden="true" />
                        <span className="value">{t.value}</span>
                      </button>
                    </li>
                  ),
                )}
              </ol>
            </div>
          ))}
        </div>

        <div className="deck">
          {webgl ? <Turntable motion={motion} /> : <p className="no-webgl">このブラウザでは3D表示が使えないため、曲目だけを表示しています。</p>}
          {current ? (
            <div className={current.side === "B" ? "note-card side-b" : "note-card"} aria-live="polite">
              <p className="note-title">
                ▶ {current.no} {current.title}
              </p>
              {current.detail.map((line) => (
                <p key={line}>{line}</p>
              ))}
            </div>
          ) : (
            !reduced && <p className="scroll-hint">スクロールして針を落とす ↓</p>
          )}
          {!reduced && current && (
            <p className="position" aria-hidden="true">
              再生位置 {Math.round(Math.max(0, (active + 0.5) / count) * 100)}%
            </p>
          )}
        </div>
      </div>
    </section>
  );
}


