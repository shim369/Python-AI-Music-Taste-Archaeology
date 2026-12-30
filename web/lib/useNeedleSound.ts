"use client";

// Ties Spotify's embedded player to the needle: needle on a track = that track's song
// plays, needle up = silence. The jukebox uses it too: there a chosen song card is the needle.
//
// Browsers only allow sound after the visitor has clicked, tapped or pressed a key once on
// the page, and scrolling does not count. Until then the needle hovers over its groove
// (`held`) and comes down with the sound. If the browser does hold the sound back, `silent`
// turns on, the page shows a play button, and the next tap or key press starts it.

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

import { loadIframeApi, type SpotifyController } from "./spotifyEmbed";

const SETTLE_MS = 300; // the needle rests this long before its song loads, so moving on quickly skips songs
const BLOCKED_MS = 1200; // no sound after this long without any click or key: assume the browser blocked it
const SLOW_MS = 5000; // the same once the page has been clicked; the song may just be slow to start
const LOAD_MS = 20000; // a player that is still loading after this long is given up on
const END_MS = 2500; // a player that stops this close to the end has finished the song
const FALSE_START_MS = 1500; // a player that stops this soon was stopped by the browser, not by a person

interface Options {
  uris: (string | null)[]; // the Spotify song of each record track, null if it has none
  record?: string; // another record gets a new player, which shows its first song and is silent
  index: number; // the record track whose turn it is
  down: boolean; // the arm has brought the needle to the record
  onStartedElsewhere: () => void; // play was pressed inside the Spotify player while the arm was away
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

export function useNeedleSound({ uris, record = "", index, down, onStartedElsewhere, onEnded }: Options): NeedleSound {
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

  // A pause belongs to one landing of the needle: put down again, it plays on from there.
  const [paused, setPaused] = useState(false);
  const lifted = down && paused;
  useEffect(() => setPaused(false), [index, down]);
  useEffect(() => void (position.current = 0), [index]);

  const uri = uris[index] ?? null;
  const wanted = down && !paused && uri !== null;

  // What the player events are compared with.
  const loaded = useRef("");
  const now = useRef({ playing: false, starting: false, startedAt: 0, commandAt: 0, wanted, uri, index, down, onStartedElsewhere, onEnded });
  now.current.wanted = wanted;
  now.current.uri = uri;
  now.current.index = index;
  now.current.down = down;
  now.current.onStartedElsewhere = onStartedElsewhere;
  now.current.onEnded = onEnded;
  const watchdog = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  // Silence only means that the browser blocks the sound once the player has loaded its song.
  const loading = useRef(true);
  const tapped = useRef(false); // the last start followed a tap
  const watch = useCallback(() => {
    clearTimeout(watchdog.current);
    watchdog.current = setTimeout(
      () => {
        if (now.current.playing || !now.current.wanted) return;
        setSilent(true);
        if (tapped.current) setStuck(true);
      },
      loading.current ? LOAD_MS : activated() ? SLOW_MS : BLOCKED_MS,
    );
  }, []);

  const requested = useRef(""); // the song the player was last told to load
  const start = useCallback((next: string, afterTap: boolean) => {
    const player = controller.current;
    if (!player) return;
    if (loaded.current !== next) {
      if (requested.current !== next) loading.current = true;
      requested.current = next;
      player.loadUri(next);
      position.current = 0;
      remaining.current = Infinity;
    }
    loaded.current = next;
    now.current.starting = true;
    now.current.commandAt = performance.now();
    tapped.current = afterTap;
    player.resume();
    watch();
  }, [watch]);

  // The player is created up front, so it is ready when the needle lands.
  useEffect(() => {
    const container = slot.current;
    const first = now.current.uri;
    if (!container || !first) return;
    let alive = true;
    // Spotify replaces this element with its iframe, so React must not own it.
    const element = document.createElement("div");
    container.append(element);

    function onUpdate({ data }: { data: { isPaused: boolean; position?: number; duration?: number } }) {
      const state = now.current;
      const time = performance.now();
      const nearEnd = remaining.current < END_MS || (!!data.duration && data.duration - (data.position ?? 0) < END_MS);
      const left = loaded.current !== state.uri; // still the song the needle has just left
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
          setPaused(false);
          if (!state.down) state.onStartedElsewhere();
        }
      } else if (wasPlaying && state.wanted && !state.starting && !left) {
        if (!activated() && time - state.startedAt < FALSE_START_MS) setSilent(true);
        else {
          setPaused(true);
          if (!nearEnd) return; // paused inside the player
          loaded.current = ""; // played again, it starts over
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
          loaded.current = first;
          requested.current = first;
          loading.current = true;
          created.addListener("ready", () => {
            loading.current = false;
            if (now.current.starting && now.current.wanted) watch();
          });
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
      loaded.current = "";
      position.current = 0;
      remaining.current = Infinity;
      Object.assign(now.current, { playing: false, starting: false });
      setReady(false);
      setPlaying(false);
    };
  }, [record, watch]);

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
    if (now.current.playing && loaded.current === uri) return;
    const timer = setTimeout(() => start(uri, false), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [ready, wanted, uri, start]);

  // Sound is waiting: the next tap or key anywhere on the page lets it through.
  useEffect(() => {
    if (!silent || !uri) return;
    const release = (event: Event) => {
      if (event instanceof KeyboardEvent && event.key === "Escape") return;
      start(uri, true);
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
    pause: useCallback(() => setPaused(true), []),
    resume: useCallback(() => setPaused(false), []),
  };
}
