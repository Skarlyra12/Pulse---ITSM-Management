import Link from "next/link";
import type { ReactNode } from "react";

import type { SlaResultPage } from "@/lib/api";
import { instant } from "@/lib/format";
import { EARLIER_VERSION, evaluationLine, slaHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

/** "Service levels" of a dataset. `results` is null when the list did not load. */
export function SlaSection({ results, children }: { results: SlaResultPage | null; children: ReactNode }) {
  return (
    <section className={ui.section} aria-labelledby="service-levels">
      <div className={ui.sectionHead}>
        <h2 id="service-levels">Service levels</h2>
      </div>
      {results === null ? (
        <p className={ui.summary}>Evaluations cannot be listed while the API is unavailable</p>
      ) : results.items.length === 0 ? (
        <p className={ui.summary}>No evaluation yet</p>
      ) : (
        <>
          <ul className={styles.lines} aria-label="Stored evaluations">
            {results.items.map((result) => (
              <li key={result.id}>
                <strong>{result.rule.name}</strong>{" "}
                <span className={ui.meta}>
                  {instant(result.created_at)}
                  {result.current ? "" : ` · ${EARLIER_VERSION}`}
                </span>
                <br />
                <Link href={slaHref(result.id)}>{evaluationLine(result)}</Link>
              </li>
            ))}
          </ul>
          {results.next_cursor ? <p className={ui.meta}>The newest 100 are listed</p> : null}
        </>
      )}
      {children}
    </section>
  );
}
