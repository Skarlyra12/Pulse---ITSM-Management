import type { Metadata } from "next";
import Link from "next/link";
import type { ReactNode } from "react";

import "./globals.css";
import styles from "./layout.module.css";

export const metadata: Metadata = {
  title: { default: "Pulse", template: "%s · Pulse" },
  description: "Discover how work actually flows.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div className={styles.shell}>
          <header className={styles.header}>
            <Link href="/" className={styles.brand}>
              {/* Three activities in sequence with a rework loop: a process map in miniature. */}
              <svg className={styles.mark} viewBox="0 0 48 32" aria-hidden="true">
                <path className={styles.markFlow} d="M12 12 H19 M29 12 H36" />
                <path className={styles.markLoop} d="M41 17 V24 H24 V17" />
                <rect x="2" y="7" width="10" height="10" />
                <rect x="19" y="7" width="10" height="10" />
                <rect x="36" y="7" width="10" height="10" />
              </svg>
              <span>
                <span className={styles.name}>Pulse</span>
                <span className={styles.tagline}>Discover how work actually flows.</span>
              </span>
            </Link>
            <nav aria-label="Main" className={styles.nav}>
              <Link href="/">Overview</Link>
              <Link href="/import">Import event log</Link>
            </nav>
          </header>
          <main className={styles.main}>{children}</main>
          <footer className={styles.footer}>
            Open source under Apache-2.0 · <a href="/third-party-notices">Third-party notices</a>
          </footer>
        </div>
      </body>
    </html>
  );
}
