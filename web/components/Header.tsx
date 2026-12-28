"use client";

import { useRouter } from "next/navigation";

import { api } from "@/lib/api";

export default function Header() {
  const router = useRouter();
  async function logout() {
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }
  return (
    <header className="site-header">
      <p className="brand">MUSIC TASTE ARCHAEOLOGY</p>
      <nav aria-label="メイン">
        <a href="/" aria-current="page">
          Home
        </a>
        <button type="button" onClick={logout}>
          ログアウト
        </button>
      </nav>
    </header>
  );
}
