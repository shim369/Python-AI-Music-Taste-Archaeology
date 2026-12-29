"use client";

// Ties Spotify's embedded player to the needle: needle on a track = that track's song
// plays, needle up = silence.
//
// Browsers only allow sound after the visitor has clicked, tapped or pressed a key once on
// the page, and scrolling does not count. Until then the needle hovers over its groove
// (`held`) and comes down with the sound. If the browser does hold the sound back, `silent`
// turns on, the page shows a play button, and the next tap or key press starts it.

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import { loadIframeApi, type SpotifyController } from "./spotifyEmbed";

const SETTLE_MS = 300; // the needle rests this long before its song loads, so moving on quickly skips songs
const BLOCKED_MS = 1200; // no sound after this long without any click or key: assume the browser blocked it
const SLOW_MS = 5000; // the same once the page has been clicked; loading may just be slow
const END_MS = 2500; // a player that stops this close to the end has finished the song
const FALSE_START_MS = 1500; // a player that stops this soon was stopped by the browser, not by a person

interface Options {
  uris: string[]; // the Spotify song of each record track
  index: number; // track under the needle, -1 = needle up
  onStartedElsewhere: (index: number) => void; // someone pressed play inside the Spotify player
  onEnded: (index: number) => void; // the song on this track played to its end
}

export interface NeedleSound {
  slot: RefObject<HTMLDivElement | null>;
  ready: boolean;
  failed: boolean;
  playing: boolean;
  silent: boolean; // the needle is down but the browser holds the sound back
  held: boolean; // the needle hovers because the sound may not have been let through yet
  stuck: boolean; // even a tap did not start it: only the Spotify player's own button can
  lifted: boolean; // paused: the arm hovers over its groove
  position: RefObject<number>; // 0..1 within the song
  pause: () => void;
  resume: () => void;
}

const activated = () => navigator.userActivation?.hasBeenActive ?? false;

export function useNeedleSound({ uris, index, onStartedElsewhere, onEnded }: Options): NeedleSound {
  const slot = useRef<HTMLDivElement>(null);
  const controller = useRef<SpotifyController | null>(null);
  const position = useRef(0);
  const remaining = useRef(Infinity); // ms left in the song at the last report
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

  // A pause belongs to one landing of the needle: moving to another track plays again.
  const [liftedAt, setLiftedAt] = useState<number | null>(null);
  const lifted = index >= 0 && liftedAt === index;
  useEffect(() => {
    setLiftedAt((at) => (at === index ? at : null));
    position.current = 0;
  }, [index]);

  const uri = uris[Math.max(0, index)] ?? null;
  const wanted = index >= 0 && !lifted && uri !== null;

  // What the player events are compared with.
  const loaded = useRef({ uri: "", track: 0 });
  const now = useRef({ playing: false, starting: false, startedAt: 0, commandAt: 0, wanted, uri, index, onStartedElsewhere, onEnded });
  now.current.wanted = wanted;
  now.current.uri = uri;
  now.current.index = index;
  now.current.onStartedElsewhere = onStartedElsewhere;
  now.current.onEnded = onEnded;
  const watchdog = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  const start = useCallback((next: string, track: number, afterTap: boolean) => {
    const player = controller.current;
    if (!player) return;
    if (loaded.current.uri !== next) {
      player.loadUri(next);
      position.current = 0;
      remaining.current = Infinity;
    }
    loaded.current = { uri: next, track };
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
  const initial = useRef(uri);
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
      const nearEnd = remaining.current < END_MS || (!!data.duration && data.duration - (data.position ?? 0) < END_MS);
      const left = loaded.current.uri !== state.uri; // still the song the needle has just left
      if (data.duration && !left) {
        position.current = Math.min(1, (data.position ?? 0) / data.duration);
        remaining.current = data.duration - (data.position ?? 0);
      }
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
      } else if (wasPlaying && state.wanted && !state.starting && !left) {
        if (!activated() && time - state.startedAt < FALSE_START_MS) setSilent(true);
        else {
          setLiftedAt(state.index);
          if (!nearEnd) return; // paused inside the player
          loaded.current.uri = ""; // played again, it starts over
          state.onEnded(state.index);
        }
      }
    }

    loadIframeApi().then(
      (api) => {
        if (!alive) return;
        api.createController(element, { uri: first, width: "100%", height: 80 }, (created) => {
          if (!alive) return created.destroy();
          controller.current = created;
          loaded.current.uri = first;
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

  useEffect(() => {
    if (!ready) return;
    if (!wanted || !uri) {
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
    if (now.current.playing && loaded.current.uri === uri) return;
    const timer = setTimeout(() => start(uri, now.current.index, false), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [ready, wanted, uri, start]);

  // Sound is waiting: the next tap or key anywhere on the page lets it through.
  useEffect(() => {
    if (!silent || !uri) return;
    const release = (event: Event) => {
      if (event instanceof KeyboardEvent && event.key === "Escape") return;
      start(uri, now.current.index, true);
    };
    window.addEventListener("pointerup", release);
    window.addEventListener("keydown", release);
    return () => {
      window.removeEventListener("pointerup", release);
      window.removeEventListener("keydown", release);
    };
  }, [silent, uri, start]);

  return {
    slot,
    ready,
    failed,
    playing,
    silent,
    held: wanted && !playing && (silent || !unlocked),
    stuck,
    lifted,
    position,
    pause: useCallback(() => setLiftedAt(now.current.index), []),
    resume: useCallback(() => setLiftedAt(null), []),
  };
}
