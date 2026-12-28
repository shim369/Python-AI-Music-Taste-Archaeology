"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";

import { api } from "@/lib/api";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/months", label: "Jukebox" },
  { href: "/queue", label: "評価" },
  { href: "/library", label: "Library" },
  { href: "/tags", label: "Tags" },
  { href: "/analysis", label: "Analysis" },
  { href: "/spotify", label: "Spotify" },
];

export default function Header() {
  const router = useRouter();
  const pathname = usePathname();
  async function logout() {
    await api.logout().catch(() => undefined);
    router.replace("/login");
  }
  return (
    <header className="site-header">
      <Link href="/" className="brand">
        MUSIC TASTE ARCHAEOLOGY
      </Link>
      <nav aria-label="メイン">
        {LINKS.map((link) => (
          <Link key={link.href} href={link.href} aria-current={pathname === link.href ? "page" : undefined}>
            {link.label}
          </Link>
        ))}
        <button type="button" onClick={logout}>
          ログアウト
        </button>
      </nav>
    </header>
  );
}
