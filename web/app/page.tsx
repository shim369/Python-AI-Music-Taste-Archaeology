"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import Header from "@/components/Header";
import TurntableHome from "@/components/TurntableHome";
import { api, ApiError, UnauthorizedError } from "@/lib/api";
import { pressRecord, type Track } from "@/lib/songs";
import { buildThemes } from "@/lib/tracklist";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; tracks: Track[] };

export default function HomePage() {
  const router = useRouter();
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    let alive = true;
    Promise.all([api.analysis(), api.tracks({ verdict: ["like"] }), api.tracks({ verdict: ["unrated"] })])
      .then(([report, liked, unrated]) => alive && setState({ kind: "ready", tracks: pressRecord(buildThemes(report), liked, unrated) }))
      .catch((error: unknown) => {
        if (error instanceof UnauthorizedError) router.replace("/login");
        else if (alive) setState({ kind: "error", message: error instanceof ApiError ? error.message : "読み込めませんでした。" });
      });
    return () => {
      alive = false;
    };
  }, [router]);

  return (
    <>
      <Header />
      <main>
        {state.kind === "loading" && <p className="status">読み込み中…</p>}
        {state.kind === "error" && (
          <p className="status" role="alert">
            {state.message}
          </p>
        )}
        {state.kind === "ready" && state.tracks.length === 0 && (
          <div className="status">
            <p>鳴らせる曲がまだありません。</p>
            <p>
              <Link href="/spotify">Spotify から曲を取り込む</Link>と、ここに並びます。
            </p>
          </div>
        )}
        {state.kind === "ready" && state.tracks.length > 0 && <TurntableHome tracks={state.tracks} />}
      </main>
      {state.kind === "ready" && state.tracks.length > 0 && <footer className="attribution">楽曲情報: Spotify</footer>}
    </>
  );
}
