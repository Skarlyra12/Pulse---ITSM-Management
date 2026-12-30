"use client";

import Link from "next/link";

import { PseudonymNotice } from "@/components/PseudonymNotice";
import type { Handover } from "@/lib/api";
import { caseHref } from "@/lib/organization";
import { eventsHref } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

const PAGE_SIZE = 100;

export function HandoversTable({ id, datasetId, query }: { id: string; datasetId: string; query: string }) {
  return (
    <PagedRows<Handover>
      path={`/api/v1/organization-results/${id}/handovers?${query}`}
      size={PAGE_SIZE}
      noun="handovers"
      what="The handovers"
      label="Handover rows"
      above={<PseudonymNotice />}
      rowKey={(item) => `${item.case_id}|${item.place}`}
      head={
        <>
          <th scope="col">Case</th>
          <th scope="col">From</th>
          <th scope="col">To</th>
        </>
      }
      row={(item) => {
        const events = eventsHref(datasetId, item.case_id);
        const end = (resource: Handover["from"], record: number) => (
          <td className={styles.name}>
            {resource.label}, <Link href={events} className={ui.mono}>record {record}</Link>
          </td>
        );
        return (
          <>
            <th scope="row" className={`${ui.mono} ${styles.wrap}`}>
              <Link href={caseHref(id, item.case_id)}>{item.case_id}</Link>
            </th>
            {end(item.from, item.from_record)}
            {end(item.to, item.to_record)}
          </>
        );
      }}
    />
  );
}
