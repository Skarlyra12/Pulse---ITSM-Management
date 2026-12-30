import Link from "next/link";
import type { ReactNode } from "react";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

/** The first line back to the parent, and the title of the page. */
export function ResultHead({
  back,
  backWords,
  title,
  meta,
  children,
}: {
  back: string;
  backWords: string;
  title: ReactNode;
  meta?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <section className={ui.section} aria-labelledby="page-title">
      <p>
        <Link href={back}>{backWords}</Link>
      </p>
      <h1 id="page-title" className={`${ui.pageTitle} ${styles.wrap}`}>
        {title}
      </h1>
      {meta ? <p className={`${ui.meta} ${styles.wrap}`}>{meta}</p> : null}
      {children}
    </section>
  );
}
