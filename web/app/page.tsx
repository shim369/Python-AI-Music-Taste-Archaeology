"use client";

import Link from "next/link";

import Header from "@/components/Header";
import Loading from "@/components/Loading";
import TurntableHome from "@/components/TurntableHome";
import { api } from "@/lib/api";
import { pressRecord } from "@/lib/songs";
import { useLoad } from "@/lib/useLoad";

const load = async () => {
  const { day, songs } = await api.daily();
  return { day, tracks: pressRecord(songs) };
};

export default function HomePage() {
  const { data: record, error } = useLoad(load);
  return (
    <>
      <Header />
      <main>
        {!record && !error && <Loading />}
        {error && (
          <p className="status" role="alert">
            {error}
          </p>
        )}
        {record && record.tracks.length === 0 && (
          <div className="status">
            <p>盤に載せる曲がまだありません。</p>
            <p>
              <Link href="/spotify">Spotify から曲を取り込む</Link>と、ここに並びます。
            </p>
          </div>
        )}
        {record && record.tracks.length > 0 && <TurntableHome day={record.day} tracks={record.tracks} />}
      </main>
      {record && record.tracks.length > 0 && <footer className="attribution">楽曲情報: Spotify</footer>}
    </>
  );
}
