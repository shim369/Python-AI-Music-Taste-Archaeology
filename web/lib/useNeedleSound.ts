"use client";

// Ties Spotify's embedded player to the needle: needle on a track = that track's song
// plays, needle up = silence.
//
// Browsers only allow sound after the visitor has clicked, tapped or pressed a key once on
// the page, and scrolling does not count. Until then the needle hovers over its groove
// (`held`) and comes down with the sound. If the browser does hold the sound back, `silent`
// turns on, the page shows a play button, and the next tap or key press starts it.

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import type { Song } from "./songs";
import { loadIframeApi, type SpotifyController } from "./spotifyEmbed";

const SETTLE_MS = 300; // the needle rests this long before its song loads, so a fast scroll skips songs
const BLOCKED_MS = 1200; // no sound after this long without any click or key: assume the browser blocked it
const SLOW_MS = 5000; // the same once the page has been clicked; loading may just be slow
const FALSE_START_MS = 1500; // a player that stops this soon was stopped by the browser, not by a person

interface Options {
  songs: Song[][]; // per record track, see pressRecord
  index: number; // track under the needle, -1 = needle up
  onStartedElsewhere: (index: number) => void; // someone pressed play inside the Spotify player
}

export interface NeedleSound {
  slot: RefObject<HTMLDivElement | null>;
  available: boolean; // there is at least one song to play
  ready: boolean;
  failed: boolean;
  playing: boolean;
  silent: boolean; // the needle is down but the browser holds the sound back
  held: boolean; // the needle hovers because the sound may not have been let through yet
  stuck: boolean; // even a tap did not start it: only the Spotify player's own button can
  lifted: boolean; // paused: the arm hovers over its groove
  song: Song | null;
  songAt: (track: number) => Song | null; // the song now on a record track
  position: RefObject<number>; // 0..1 within the song
  pause: () => void;
  resume: () => void;
  next: () => void;
}

const activated = () => navigator.userActivation?.hasBeenActive ?? false;

export function useNeedleSound({ songs, index, onStartedElsewhere }: Options): NeedleSound {
  const slot = useRef<HTMLDivElement>(null);
  const controller = useRef<SpotifyController | null>(null);
  const position = useRef(0);
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [silent, setSilent] = useState(false);
  const [stuck, setStuck] = useState(false);

  const [unlocked, setUnlocked] = useState(false); // clicked, tapped or typed on once
  useEffect(() => {
    if (activated()) return setUnlocked(true);
    const unlock = () => setUnlocked(true);
    window.addEventListener("pointerup", unlock);
    window.addEventListener("keydown", unlock);
    return () => {
      window.removeEventListener("pointerup", unlock);
      window.removeEventListener("keydown", unlock);
    };
  }, []);
  const [skips, setSkips] = useState<number[]>([]);

  // A pause belongs to one landing of the needle: moving to another track plays again.
  const [liftedAt, setLiftedAt] = useState<number | null>(null);
  const lifted = index >= 0 && liftedAt === index;
  useEffect(() => setLiftedAt((at) => (at === index ? at : null)), [index]);

  const pick = useCallback((track: number): Song | null => songs[track]?.[(skips[track] ?? 0) % songs[track].length] ?? null, [songs, skips]);
  const firstWithSong = songs.findIndex((s) => s.length > 0);
  const available = firstWithSong >= 0;
  const song = pick(index >= 0 ? index : firstWithSong);
  const wanted = index >= 0 && !lifted && song !== null;

  // What the player events are compared with.
  const loaded = useRef({ uri: "", track: 0 });
  const now = useRef({ playing: false, starting: false, startedAt: 0, commandAt: 0, wanted, index, onStartedElsewhere });
  now.current.wanted = wanted;
  now.current.index = index;
  now.current.onStartedElsewhere = onStartedElsewhere;
  const watchdog = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const start = useCallback((next: Song, track: number, afterTap: boolean) => {
    const player = controller.current;
    if (!player) return;
    if (loaded.current.uri !== next.uri) {
      player.loadUri(next.uri);
      position.current = 0;
    }
    loaded.current = { uri: next.uri, track };
    now.current.starting = true;
    now.current.commandAt = performance.now();
    player.resume();
    clearTimeout(watchdog.current);
    watchdog.current = setTimeout(
      () => {
        if (now.current.playing || !now.current.wanted) return;
        setSilent(true);
        if (afterTap) setStuck(true);
      },
      activated() ? SLOW_MS : BLOCKED_MS,
    );
  }, []);

  // The player is created up front, so it is ready when the needle lands.
  const initial = useRef(song);
  useEffect(() => {
    const container = slot.current;
    const first = initial.current;
    if (!container || !first) return;
    let alive = true;
    // Spotify replaces this element with its iframe, so React must not own it.
    const element = document.createElement("div");
    container.append(element);

    function onUpdate({ data }: { data: { isPaused: boolean; position?: number; duration?: number } }) {
      const state = now.current;
      const time = performance.now();
      if (data.duration) position.current = Math.min(1, (data.position ?? 0) / data.duration);
      const wasPlaying = state.playing;
      state.playing = !data.isPaused;
      setPlaying(state.playing);

      if (state.playing) {
        if (wasPlaying) {
          // A song change without a stop in between: the new song has settled by now.
          if (time - state.commandAt > FALSE_START_MS) state.starting = false;
          return;
        }
        state.starting = false;
        state.startedAt = time;
        setSilent(false);
        setStuck(false);
        // Play pressed inside the Spotify player while the needle was up or paused.
        if (!state.wanted && time - state.commandAt > FALSE_START_MS) {
          setLiftedAt(null);
          if (state.index < 0) state.onStartedElsewhere(loaded.current.track);
        }
      } else if (wasPlaying && state.wanted && !state.starting) {
        if (!activated() && time - state.startedAt < FALSE_START_MS) setSilent(true);
        else setLiftedAt(state.index); // paused inside the player, or the song ended
      }
    }

    loadIframeApi().then(
      (api) => {
        if (!alive) return;
        api.createController(element, { uri: first.uri, width: "100%", height: 80 }, (created) => {
          if (!alive) return created.destroy();
          controller.current = created;
          loaded.current.uri = first.uri;
          created.addListener("playback_update", onUpdate);
          setReady(true);
        });
      },
      () => alive && setFailed(true),
    );
    return () => {
      alive = false;
      clearTimeout(watchdog.current);
      controller.current?.destroy();
      controller.current = null;
      container.replaceChildren();
      setReady(false);
    };
  }, []);

  const uri = song?.uri;
  useEffect(() => {
    if (!ready) return;
    if (!wanted || !song) {
      setSilent(false);
      setStuck(false);
      clearTimeout(watchdog.current);
      if (now.current.playing || now.current.starting) {
        now.current.starting = false;
        now.current.commandAt = performance.now();
        controller.current?.pause();
      }
      return;
    }
    if (now.current.playing && loaded.current.uri === song.uri) return;
    const timer = setTimeout(() => start(song, now.current.index, false), SETTLE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ready, wanted, uri, start]);

  // Sound is waiting: the next tap or key anywhere on the page lets it through.
  useEffect(() => {
    if (!silent || !song) return;
    const release = (event: Event) => {
      if (event instanceof KeyboardEvent && event.key === "Escape") return;
      start(song, now.current.index, true);
    };
    window.addEventListener("pointerup", release);
    window.addEventListener("keydown", release);
    return () => {
      window.removeEventListener("pointerup", release);
      window.removeEventListener("keydown", release);
    };
  }, [silent, song, start]);

  return {
    slot,
    available,
    ready,
    failed,
    playing,
    silent,
    held: wanted && !playing && (silent || !unlocked),
    stuck,
    lifted,
    song,
    songAt: pick,
    position,
    pause: useCallback(() => setLiftedAt(now.current.index), []),
    resume: useCallback(() => setLiftedAt(null), []),
    next: useCallback(() => {
      const track = Math.max(0, now.current.index);
      setSkips((all) => Object.assign([...all], { [track]: (all[track] ?? 0) + 1 }));
      setLiftedAt(null);
    }, []),
  };
}
