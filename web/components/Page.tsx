import type { ReactNode } from "react";

import Header from "./Header";

// The liner-notes title block at the top of a page.
export function PageTitle({ kicker, title, lead }: { kicker: string; title: string; lead?: string }) {
  return (
    <>
      <p className="kicker">{kicker}</p>
      <h1 className="page-title">{title}</h1>
      {lead && <p className="lead">{lead}</p>}
    </>
  );
}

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
        <PageTitle kicker={kicker} title={title} lead={lead} />
        {children}
      </main>
      {footer && <footer className="attribution">{footer}</footer>}
    </>
  );
}
