"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/months", label: "Jukebox" },
  { href: "/queue", label: "評価" },
  { href: "/hypotheses", label: "仮説と選曲" },
  { href: "/library", label: "Library" },
  { href: "/tags", label: "Tags" },
  { href: "/analysis", label: "Analysis" },
  { href: "/playlists", label: "Playlists" },
  { href: "/spotify", label: "Spotify" },
];

export default function Header() {
  const router = useRouter();
  const pathname = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const headerRef = useRef<HTMLElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    function onPointerDown(event: PointerEvent) {
      if (event.target instanceof Node && !headerRef.current?.contains(event.target)) setMenuOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setMenuOpen(false);
        menuButtonRef.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  async function logout() {
    setMenuOpen(false);
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }
  return (
    <header className="site-header" ref={headerRef}>
      <Link href="/" className="brand" onClick={() => setMenuOpen(false)}>
        MUSIC TASTE ARCHAEOLOGY
      </Link>
      <button
        ref={menuButtonRef}
        type="button"
        className="menu-toggle"
        aria-label={menuOpen ? "メニューを閉じる" : "メニューを開く"}
        aria-expanded={menuOpen}
        aria-controls="main-navigation"
        onClick={() => setMenuOpen((open) => !open)}
      >
        <span aria-hidden="true" />
        <span aria-hidden="true" />
        <span aria-hidden="true" />
      </button>
      <nav id="main-navigation" aria-label="メイン" hidden={!menuOpen}>
        <div className="menu-heading">
          <span className="menu-eyebrow">MUSIC TASTE ARCHAEOLOGY</span>
          <span className="menu-title">Explore<span aria-hidden="true">.</span></span>
          <span className="menu-caption">あなたの音楽を、たどる。</span>
        </div>
        <div className="menu-links">
          {LINKS.map((link) => (
            <Link key={link.href} href={link.href} aria-current={pathname === link.href ? "page" : undefined} onClick={() => setMenuOpen(false)}>
              {link.label}
            </Link>
          ))}
        </div>
        <button type="button" onClick={logout}>
          ログアウト
        </button>
      </nav>
    </header>
  );
}
