"use client";

import styles from "@/components/analytics/analytics.module.css";
import { reasonLabel, statusLabel, waitingSource } from "@/components/analytics/text";
import { PagedFooter } from "@/components/PagedFooter";
import { PseudonymNotice } from "@/components/PseudonymNotice";
import type { Execution } from "@/lib/api";
import { duration, instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../../ui.module.css";

const PAGE_SIZE = 50;

/** Every paired execution and every lifecycle event that could not be paired, with why. */
export function ExecutionTable({ path, status }: { path: string; status: string | null }) {
  const page = usePaged<Execution>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="executions">
      <div className={ui.sectionHead}>
        <h2 id="executions">Executions and unpaired events</h2>
        <span className={ui.meta}>one row per paired execution, or per event that could not be paired</span>
      </div>
      <form method="get" className={styles.filters} aria-label="Filter the executions">
        <div className={ui.field}>
          <label className={ui.label} htmlFor="execution-status">
            Status
          </label>
          <select id="execution-status" name="status" className={ui.select} defaultValue={status ?? ""}>
            <option value="">Any</option>
            <option value="paired">Paired</option>
            <option value="missing_start">Missing start</option>
            <option value="missing_complete">Missing complete</option>
            <option value="ambiguous">Ambiguous</option>
          </select>
        </div>
        <button type="submit" className={ui.button}>
          Apply
        </button>
      </form>
      <PseudonymNotice />
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Status</th>
              <th scope="col">Start</th>
              <th scope="col">Complete</th>
              <th scope="col" className={ui.numeric}>
                Processing
              </th>
              <th scope="col" className={ui.numeric}>
                Waiting
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((row) => (
              <tr key={`${row.start?.event_id ?? ""}${row.complete?.event_id ?? ""}`}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {row.case_id}
                </th>
                <td>
                  {statusLabel(row.status)}
                  {row.reason ? <span className={ui.meta}> · {reasonLabel(row.reason)}</span> : null}
                </td>
                <td className={`${ui.mono} ${ui.nowrap}`}>
                  {row.start ? `${instant(row.start.timestamp)}${row.start.resource ? ` · ${row.start.resource}` : ""}` : "-"}
                </td>
                <td className={`${ui.mono} ${ui.nowrap}`}>
                  {row.complete
                    ? `${instant(row.complete.timestamp)}${row.complete.resource ? ` · ${row.complete.resource}` : ""}`
                    : "-"}
                </td>
                <td className={ui.numeric}>{row.duration_us === null ? "-" : duration(row.duration_us)}</td>
                <td className={ui.numeric}>
                  {row.waiting_us === null ? (
                    "-"
                  ) : (
                    <>
                      {duration(row.waiting_us)}
                      {row.previous_completion ? (
                        <span className={`${ui.meta} ${ui.cellNote}`}>{waitingSource(row.previous_completion)}</span>
                      ) : null}
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="executions"
      />
    </section>
  );
}
