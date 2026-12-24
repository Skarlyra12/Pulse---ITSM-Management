import Link from "next/link";

import type { ConformanceResult } from "@/lib/api";
import { instant } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** The first lines of a page behind a result: the way back, the question, the version. */
export function ResultHead({
  result,
  title,
  back,
  backWords,
  children,
}: {
  result: ConformanceResult;
  title: string;
  back: string;
  backWords: string;
  children?: React.ReactNode;
}) {
  return (
    <section className={ui.section} aria-labelledby="page-title">
      <p>
        <Link href={back}>{backWords}</Link>
      </p>
      <h1 id="page-title" className={`${ui.pageTitle} ${styles.wrap}`}>
        {title}
      </h1>
      <p className={`${ui.meta} ${styles.wrap}`}>
        Checked against {result.model.name} · {instant(result.created_at)}
        {result.current ? "" : " · from an earlier version of this code"}
      </p>
      {children}
    </section>
  );
}
