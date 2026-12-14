"use client";

import { PagedFooter } from "@/components/PagedFooter";
import type { Schemas } from "@/lib/api";
import { instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../../ui.module.css";

const PAGE_SIZE = 50;

export function TransitionPairs({ path }: { path: string }) {
  const page = usePaged<Schemas["EventPairView"]>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="pairs">
      <div className={ui.sectionHead}>
        <h2 id="pairs">Event pairs</h2>
        <span className={ui.meta}>each pair is one count: the second event directly follows the first</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">From</th>
              <th scope="col" className={ui.numeric}>
                Record<span className={ui.visuallyHidden}> of the first event</span>
              </th>
              <th scope="col">To</th>
              <th scope="col" className={ui.numeric}>
                Record<span className={ui.visuallyHidden}> of the next event</span>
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
                <td className={ui.numeric}>{pair.source.source_sequence}</td>
                <td className={`${ui.mono} ${ui.nowrap}`}>{instant(pair.target.timestamp)}</td>
                <td className={ui.numeric}>{pair.target.source_sequence}</td>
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
