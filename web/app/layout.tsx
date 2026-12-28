import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "./globals.css";

export const metadata: Metadata = {
  title: "Music Taste Archaeology",
  description: "自分の評価から、音楽の好みを読み解く",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { themeColor: "#f2ede3" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ja">
      <body>{children}</body>
    </html>
  );
}
