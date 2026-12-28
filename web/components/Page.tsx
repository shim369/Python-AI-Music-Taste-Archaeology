import type { ReactNode } from "react";

import Header from "./Header";

// Shell for the inner pages: header, a liner-notes title block, then the content.
export default function Page({
  kicker,
  title,
  lead,
  children,
  footer,
}: {
  kicker: string;
  title: string;
  lead?: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <>
      <Header />
      <main className="page">
        <p className="kicker">{kicker}</p>
        <h1 className="page-title">{title}</h1>
        {lead && <p className="lead">{lead}</p>}
        {children}
      </main>
      {footer && <footer className="attribution">{footer}</footer>}
    </>
  );
}
