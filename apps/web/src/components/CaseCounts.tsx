"use client";

import { PagedFooter } from "@/components/PagedFooter";
import type { Schemas } from "@/lib/api";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../app/ui.module.css";

const PAGE_SIZE = 50;

/** Cases behind a count, with how many events (or pairs) each contributes. */
export function CaseCounts({ path, unit }: { path: string; unit: string }) {
  const page = usePaged<Schemas["CaseCountView"]>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="cases">
      <div className={ui.sectionHead}>
        <h2 id="cases">Cases</h2>
        <span className={ui.meta}>by case ID</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col" className={ui.numeric}>
                {unit}
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((item) => (
              <tr key={item.case_id}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {item.case_id}
                </th>
                <td className={ui.numeric}>{count(item.count)}</td>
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
