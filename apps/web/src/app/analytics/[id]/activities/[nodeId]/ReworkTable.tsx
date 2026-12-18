"use client";

import { PagedFooter } from "@/components/PagedFooter";
import type { ReworkCase } from "@/lib/api";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../../ui.module.css";

const PAGE_SIZE = 50;

export function ReworkTable({ path }: { path: string }) {
  const page = usePaged<ReworkCase>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="rework">
      <div className={ui.sectionHead}>
        <h2 id="rework">Cases with rework</h2>
        <span className={ui.meta}>executed more than once in the same case</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col" className={ui.numeric}>
                Executions
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((row) => (
              <tr key={row.case_id}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {row.case_id}
                </th>
                <td className={ui.numeric}>{count(row.executions)}</td>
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
        noun="cases with rework"
      />
    </section>
  );
}
