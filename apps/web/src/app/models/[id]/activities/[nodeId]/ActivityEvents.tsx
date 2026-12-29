"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { PseudonymNotice } from "@/components/PseudonymNotice";
import type { Schemas } from "@/lib/api";
import { instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../../../ui.module.css";

const PAGE_SIZE = 50;

export function ActivityEvents({ path }: { path: string }) {
  const page = usePaged<Schemas["ProvenanceEvent"]>(path, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="events">
      <div className={ui.sectionHead}>
        <h2 id="events">Events</h2>
        <span className={ui.meta}>every event counted for this activity, in trace order</span>
      </div>
      <PseudonymNotice />
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Timestamp</th>
              <th scope="col">Lifecycle</th>
              <th scope="col">Resource</th>
              <th scope="col" className={ui.numeric}>
                Record
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((event) => (
              <tr key={event.event_id}>
                <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                  {event.case_id}
                </th>
                <td className={`${ui.mono} ${ui.nowrap}`}>{instant(event.timestamp)}</td>
                <td className={ui.mono}>{event.lifecycle ?? ""}</td>
                <td>{event.resource ?? ""}</td>
                <td className={ui.numeric}>{event.source_sequence}</td>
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
        noun="events"
      />
    </section>
  );
}
