"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import type { ConformanceCase } from "@/lib/api";
import { caseHref, formHref, STEPS_AT_ONE_INSTANT, verdictLabel } from "@/lib/conformance";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { firstInstants, FormLine } from "./FormLine";
import styles from "./conformance.module.css";

const PAGE_SIZE = 100;
const SHOWN_STEPS = 12;

// The API's title for a name that the result does not have; the hook keeps no problem type.
const UNKNOWN_ACTIVITY = "Activity not in the result";

/** `title` is a sentence that may be said only once the list has loaded. */
export function CasesTable({ resultId, path, title }: { resultId: string; path: string; title?: string }) {
  const page = usePaged<ConformanceCase>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    if (title !== undefined && page.error.startsWith(UNKNOWN_ACTIVITY)) {
      return <p className={ui.summary}>This result has no such activity</p>;
    }
    return <ListFailure what="The cases" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {title !== undefined && (!page.loading || page.items.length > 0) ? (
        <p className={styles.answer}>{title}</p>
      ) : null}
      {page.items.some((row) => row.form?.instants.some((size) => size > 1)) ? (
        <p className={ui.meta}>{STEPS_AT_ONE_INSTANT}</p>
      ) : null}
      {page.items.length > 0 ? (
        <ScrollTable label="Case rows">
          <table className={`${ui.table} ${styles.rows}`} aria-busy={page.loading}>
            <thead>
              <tr>
                <th scope="col">Case</th>
                <th scope="col">Verdict</th>
                <th scope="col" className={ui.numeric}>
                  Deviations
                </th>
                <th scope="col">Steps</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((row) => {
                const form = row.form;
                const groups = form ? firstInstants(form.first_steps, form.instants, SHOWN_STEPS) : [];
                const shown = groups.reduce((sum, group) => sum + group.length, 0);
                return (
                  <tr key={row.case_id}>
                    <th scope="row" className={`${ui.mono} ${styles.name}`}>
                      <Link href={caseHref(resultId, row.case_id)}>{row.case_id}</Link>
                    </th>
                    <td>{verdictLabel(row)}</td>
                    <td className={ui.numeric}>
                      {row.verdict === "deviating" ? (
                        <span className={styles.label} aria-hidden="true">
                          Deviations
                        </span>
                      ) : null}
                      {row.cost !== null ? (
                        <Link href={caseHref(resultId, row.case_id)}>{count(row.cost)}</Link>
                      ) : row.not_listed !== null ? (
                        // The column does not wrap figures; these words may.
                        <span className={ui.cellNote}>
                          not listed: limit for {row.not_listed === "form" ? "one explanation" : "all explanations"}
                        </span>
                      ) : null}
                    </td>
                    <td className={styles.formColumn}>
                      {form ? (
                        <FormLine
                          label={`Steps of case ${row.case_id}`}
                          groups={groups}
                          hidden={form.step_count - shown}
                          moreHref={formHref(resultId, form.number)}
                        />
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="cases"
      />
    </>
  );
}
