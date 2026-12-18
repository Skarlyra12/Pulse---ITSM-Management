"use client";

import { PagedFooter } from "@/components/PagedFooter";
import type { ElapsedPair } from "@/lib/api";
import { duration, instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../../ui.module.css";

const PAGE_SIZE = 50;

/** The event pairs behind the distribution, with the time between them. */
export function PairTable({ path }: { path: string }) {
  const page = usePaged<ElapsedPair>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="pairs">
      <div className={ui.sectionHead}>
        <h2 id="pairs">Event pairs</h2>
        <span className={ui.meta}>each pair is one value of the distribution</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">From</th>
              <th scope="col">To</th>
              <th scope="col" className={ui.numeric}>
                Time between
              </th>
              <th scope="col" className={ui.numeric}>
                Records
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((pair) => (
              <tr key={pair.source.event_id}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {pair.case_id}
                </th>
                <td className={`${ui.mono} ${ui.nowrap}`}>{instant(pair.source.timestamp)}</td>
                <td className={`${ui.mono} ${ui.nowrap}`}>{instant(pair.target.timestamp)}</td>
                <td className={ui.numeric}>{duration(pair.elapsed_us)}</td>
                <td className={ui.numeric}>
                  {pair.source.source_sequence}, {pair.target.source_sequence}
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
        noun="event pairs"
      />
    </section>
  );
}
