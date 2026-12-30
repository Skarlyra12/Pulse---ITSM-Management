"use client";

import Link from "next/link";

import type { OrganizationCase } from "@/lib/api";
import { count } from "@/lib/format";
import {
  caseHref,
  handoversHref,
  returnCell,
  rowFigure,
  SUMMED_COLUMN,
  type Summed,
} from "@/lib/organization";
import { eventsHref } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

const PAGE_SIZE = 100;

export function CasesTable({
  id,
  datasetId,
  query,
  extra,
}: {
  id: string;
  datasetId: string;
  query: string;
  /** The class whose own count the last column shows. */
  extra: Summed | null;
}) {
  return (
    <PagedRows<OrganizationCase>
      path={`/api/v1/organization-results/${id}/cases${query ? `?${query}` : ""}`}
      size={PAGE_SIZE}
      noun="cases"
      what="The cases"
      label="Case rows"
      rowKey={(item) => item.case_id}
      head={
        <>
          <th scope="col">Case</th>
          <th scope="col" className={ui.numeric}>
            Steps
          </th>
          <th scope="col" className={ui.numeric}>
            Resources
          </th>
          <th scope="col" className={ui.numeric}>
            Handovers
          </th>
          <th scope="col">Return</th>
          {extra ? (
            <th scope="col" className={ui.numeric}>
              {SUMMED_COLUMN[extra]}
            </th>
          ) : null}
        </>
      }
      row={(item) => {
        const events = eventsHref(datasetId, item.case_id);
        return (
          <>
            <th scope="row" className={`${ui.mono} ${styles.wrap}`}>
              <Link href={caseHref(id, item.case_id)}>{item.case_id}</Link>
            </th>
            <td className={ui.numeric}>
              <Link href={events}>{count(item.steps)}</Link>
              <span className={ui.cellNote}>
                <Link href={events}>{count(item.attributed_steps)}</Link> name a resource
              </span>
            </td>
            <td className={ui.numeric}>
              <Link href={events}>{count(item.resources)}</Link>
            </td>
            <td className={ui.numeric}>
              <Link href={handoversHref(id, { case: item.case_id })}>{count(item.handovers)}</Link>
            </td>
            <td>{returnCell(item.returns)}</td>
            {extra ? (
              <td className={ui.numeric}>
                <Link href={events}>{count(rowFigure(item, extra))}</Link>
              </td>
            ) : null}
          </>
        );
      }}
    />
  );
}
