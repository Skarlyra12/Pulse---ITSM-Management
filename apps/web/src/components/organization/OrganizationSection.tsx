import Link from "next/link";
import type { ReactNode } from "react";

import type { OrganizationResultPage } from "@/lib/api";
import { instant } from "@/lib/format";
import { analysisHref, analysisLine, EARLIER_VERSION } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

/** "Resources and handovers" of a dataset. `results` is null when the list did not load. */
export function OrganizationSection({
  results,
  children,
}: {
  results: OrganizationResultPage | null;
  children: ReactNode;
}) {
  return (
    <section className={ui.section} aria-labelledby="organization">
      <div className={ui.sectionHead}>
        <h2 id="organization">Resources and handovers</h2>
      </div>
      {results === null ? (
        <p className={ui.summary}>Analyses cannot be listed while the API is unavailable</p>
      ) : results.items.length === 0 ? (
        <p className={ui.summary}>No analysis yet</p>
      ) : (
        <>
          <ul className={styles.lines} aria-label="Stored analyses">
            {results.items.map((result) => (
              <li key={result.id}>
                <Link href={analysisHref(result.id)}>{analysisLine(result)}</Link>{" "}
                <span className={ui.meta}>
                  {instant(result.created_at)}
                  {result.current ? "" : ` · ${EARLIER_VERSION}`}
                </span>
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
