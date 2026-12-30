"use client";

import gsap from "gsap";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { deckAt, grooveOf } from "@/lib/deck";
import { bandAt } from "@/lib/geometry";
import type { Track } from "@/lib/songs";
import { usePrefersReducedMotion, useWebGL } from "@/lib/useLoad";
import { useNeedleSound } from "@/lib/useNeedleSound";
import SpotifyLink from "./SpotifyLink";
import type { TurntableMotion } from "./Turntable";

const Turntable = dynamic(() => import("./Turntable"), { ssr: false });

const SCROLL_VH = 80; // the way down for the needle: less than a page, so one Page Down is enough
const LANDS_AT = 0.9; // of that way; the rest keeps the needle from lifting at the slightest touch
const FOLLOW_S = 0.7; // the arm follows the scroll with a little inertia
const MOVE_S = 0.7; // from one song to another

// Reasons for choosing a song that are not worth a label. Records from before Dec 30, 2026 can still carry the second one.
const UNSAID = ["評価待ち", "好きなアーティスト"];

export default function TurntableHome({ day, tracks }: { day: string; tracks: Track[] }) {
  const section = useRef<HTMLElement>(null);
  const count = tracks.length;
  const uris = useMemo(() => tracks.map((t) => t.uri), [tracks]);
  const arm = useRef({ landing: 0 }); // 0 = on its rest, 1 = needle on the record
  const needle = useRef({ groove: grooveOf(0, count), hop: 0 });
  const motion = useRef<TurntableMotion>({ deck: deckAt(0, 0), song: 0 });
  const [down, setDown] = useState(false);
  const [parked, setParked] = useState(true); // the arm has not set off yet
  const [track, setTrack] = useState(0); // the song whose turn it is
  const webgl = useWebGL();
  const reduced = usePrefersReducedMotion();

  const draw = useCallback(() => {
    const { landing } = arm.current;
    const deck = deckAt(Math.min(1, landing), needle.current.groove);
    deck.lift = Math.max(deck.lift, needle.current.hop);
    motion.current.deck = deck;
    setDown(landing >= 1);
    setParked(landing < 0.05);
  }, []);

  // Scrolling brings the needle down and takes it up again. It never changes the song.
  useEffect(() => {
    const element = section.current;
    const at = arm.current;
    if (!element) return;
    const follow = () => {
      const way = element.offsetHeight - window.innerHeight;
      const landing = way > 0 ? Math.min(1.05, Math.max(0, (window.scrollY - element.offsetTop) / way) / LANDS_AT) : 0;
      gsap.killTweensOf(at);
      if (!reduced) return void gsap.to(at, { landing, duration: FOLLOW_S, ease: "power3.out", onUpdate: draw });
      at.landing = landing < 1 ? 0 : 1;
      draw();
    };
    window.addEventListener("scroll", follow, { passive: true });
    window.addEventListener("resize", follow);
    follow();
    return () => {
      window.removeEventListener("scroll", follow);
      window.removeEventListener("resize", follow);
      gsap.killTweensOf(at);
    };
  }, [reduced, draw]);

  // A visit starts with the arm on its rest, also after a reload further down.
  useEffect(() => {
    const before = history.scrollRestoration;
    history.scrollRestoration = "manual";
    window.scrollTo(0, 0);
    return () => void (history.scrollRestoration = before);
  }, []);

  // The buttons bring the needle down the same way: by scrolling.
  const land = useCallback(() => {
    const element = section.current;
    if (element) window.scrollTo({ top: element.offsetTop + element.offsetHeight - window.innerHeight, behavior: reduced ? "instant" : "smooth" });
  }, [reduced]);

  // Takes the needle over to another song: up, across, down.
  const move = useCallback(
    (index: number) => {
      const at = needle.current;
      const groove = grooveOf(index, count);
      gsap.killTweensOf(at);
      motion.current.song = 0;
      setTrack(index);
      // In a background tab nothing animates, but the record should play on.
      if (reduced || document.hidden) {
        Object.assign(at, { groove, hop: 0 });
        return draw();
      }
      gsap.to(at, {
        groove,
        duration: MOVE_S,
        ease: "power2.inOut",
        onUpdate() {
          at.hop = Math.sin(this.progress() * Math.PI) * 0.5;
          draw();
        },
      });
    },
    [count, reduced, draw],
  );
  useEffect(() => {
    const at = needle.current;
    return () => gsap.killTweensOf(at);
  }, []);

  const select = useCallback(
    (index: number) => {
      move(index);
      if (!down) land();
    },
    [move, land, down],
  );

  // A song played to its end is followed by the next one; the needle stays up after the last.
  const sound = useNeedleSound({
    uris,
    index: track,
    down,
    onStartedElsewhere: land,
    onEnded: (index) => {
      if (index + 1 < count) move(index + 1);
    },
  });
  const { playing, silent, held, stuck, lifted, position } = sound;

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
    if (!down) land();
    else if (lifted) sound.resume();
    else if (!silent) sound.pause(); // while silent, the tap itself lets the sound through
  }
  function onRecord(radius: number) {
    const target = bandAt(radius, count);
    if (!down || target === track) toggle();
    else move(target);
  }

  const current = tracks[track];
  const stateClass = [playing && "is-playing", silent && "is-waiting", stuck && "is-stuck", parked && "is-parked"].filter(Boolean).join(" ");
  const date = day.replaceAll("-", ".");

  return (
    <section ref={section} className={`turntable-home ${stateClass}`} style={{ height: `${100 + SCROLL_VH}vh` }} aria-label="今日の盤">
      <div className="turntable-stage">
        <div className="deck">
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
            />
          ) : (
            <p className="no-webgl">このブラウザでは3D表示が使えないため、曲目だけを表示しています。</p>
          )}
          {/* The browser waits for a tap. Any tap on the page will do; this shows that one is needed. */}
          {silent && !stuck && <button type="button" className="tap-to-play" aria-label="音を出す" />}
          <span className="scroll-cue" aria-hidden="true">
            <i />
          </span>
        </div>

        <div className="sleeve-title">
          <p className="kicker">TODAY’S RECORD · {date}</p>
          <h1>今日の盤に、針を落とす。</h1>
        </div>

        <div className="transport">
          <button type="button" className="cue" onClick={toggle} disabled={!sound.ready} aria-label={down && !lifted && !silent ? "針を上げて停止" : "針を落として再生"}>
            <span className="cue-icon" aria-hidden="true">
              <i />
              <i />
            </span>
          </button>
          <div ref={sound.slot} className="liked-embed" />
          <button type="button" className="next" onClick={() => move(track + 1)} disabled={!down || track === count - 1} aria-label="次へ">
            <span aria-hidden="true" />
          </button>
          {sound.failed && <p className="form-error">Spotify のプレーヤーを読み込めませんでした。</p>}
          <p className="visually-hidden" role="status">
            {playing ? `${current.no} ${current.track.title} を再生中` : ""}
          </p>
        </div>

        <ol className="songs" aria-label="曲目">
          {tracks.map((t, i) => {
            const current = down && i === track;
            return (
              <li key={t.no}>
                <button type="button" className={current ? "track current" : "track"} onClick={() => select(i)} aria-current={current ? "true" : undefined}>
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
                  {!UNSAID.includes(t.label) && (
                    <>
                      <span className="dots" aria-hidden="true" />
                      <span className="theme">{t.label}</span>
                    </>
                  )}
                </button>
                <SpotifyLink url={t.track.spotify_url} title={t.track.title} />
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
