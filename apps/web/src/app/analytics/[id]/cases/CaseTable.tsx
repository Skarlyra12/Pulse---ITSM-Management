"use client";

import { statusLabel, reasonLabel } from "@/components/analytics/text";
import { PagedFooter } from "@/components/PagedFooter";
import type { CaseContribution } from "@/lib/api";
import { count, duration, instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../ui.module.css";

const PAGE_SIZE = 50;

/** One row per case: the events that bound it, its span, its status and its rework. */
export function CaseTable({ path }: { path: string }) {
  const page = usePaged<CaseContribution>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="case-rows">
      <h2 id="case-rows" className={ui.visuallyHidden}>
        Case rows
      </h2>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Status</th>
              <th scope="col" className={ui.numeric}>
                Span
              </th>
              <th scope="col">First event</th>
              <th scope="col">Last event</th>
              <th scope="col" className={ui.numeric}>
                Events
              </th>
              <th scope="col" className={ui.numeric}>
                Rework
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((row) => (
              <tr key={row.case_id}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {row.case_id}
                </th>
                <td>
                  {statusLabel(row.status)}
                  {row.status_reason ? <span className={ui.meta}> · {reasonLabel(row.status_reason)}</span> : null}
                  {row.contributes_to_throughput ? <span className={ui.meta}> · in throughput</span> : null}
                </td>
                <td className={ui.numeric}>{duration(row.span_us)}</td>
                <td>
                  {row.first_event.activity} <span className={`${ui.mono} ${ui.meta}`}>{instant(row.first_event.timestamp)}</span>
                </td>
                <td>
                  {row.last_event.activity} <span className={`${ui.mono} ${ui.meta}`}>{instant(row.last_event.timestamp)}</span>
                </td>
                <td className={ui.numeric}>{count(row.events)}</td>
                <td className={ui.numeric}>{count(row.rework_executions)}</td>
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
        noun="cases"
      />
    </section>
  );
}
