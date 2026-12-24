import Link from "next/link";
import type { ReactNode } from "react";

import { ScrollTable } from "@/components/ScrollTable";
import type { ConformanceResultPage } from "@/lib/api";
import { resultHref, summaryWords } from "@/lib/conformance";
import { instant } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/**
 * The section "Conformance" of a dataset. `results` is null when the list did not load, so that
 * it is never shown as an empty one. The request control is the child.
 */
export function ConformanceSection({
  results,
  children,
}: {
  results: ConformanceResultPage | null;
  children: ReactNode;
}) {
  return (
    <section className={ui.section} aria-labelledby="conformance">
      <div className={ui.sectionHead}>
        <h2 id="conformance">Conformance</h2>
      </div>
      {results === null ? (
        <p className={ui.summary}>Checks cannot be listed while the API is unavailable</p>
      ) : results.items.length === 0 ? (
        <p className={ui.summary}>No check yet</p>
      ) : (
        <>
          <ScrollTable label="Computed checks">
            <table className={ui.table}>
              <thead>
                <tr>
                  <th scope="col">Model</th>
                  <th scope="col">Checked</th>
                  <th scope="col">Verdicts</th>
                </tr>
              </thead>
              <tbody>
                {results.items.map((result) => (
                  <tr key={result.id}>
                    <th scope="row" className={styles.name}>
                      <Link href={resultHref(result.id)}>{result.model.name}</Link>
                      {result.current ? "" : " (older version)"}
                    </th>
                    <td className={ui.mono}>{instant(result.created_at)}</td>
                    <td className={styles.figures}>{summaryWords(result)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTable>
          {results.next_cursor ? <p className={ui.meta}>The newest 100 are listed</p> : null}
        </>
      )}
      {children}
    </section>
  );
}
