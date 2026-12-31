"use client";

import Link from "next/link";

import { PseudonymNotice } from "@/components/PseudonymNotice";
import type { OrganizationResource } from "@/lib/api";
import { count } from "@/lib/format";
import { casesHref, handoversHref, resourceHref, stepShare } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

const PAGE_SIZE = 100;
const NUMERIC = ["Steps", "Share of steps", "Cases", "Gives", "Receives", "Cases that return to it", "Cases that may return to it"];

export function ResourcesTable({ id, attributed }: { id: string; attributed: number }) {
  return (
    <PagedRows<OrganizationResource>
      path={`/api/v1/organization-results/${id}/resources`}
      size={PAGE_SIZE}
      noun="resources"
      what="The resources"
      label="Resource rows"
      above={<PseudonymNotice />}
      rowKey={(item) => String(item.resource.number)}
      head={
        <>
          <th scope="col">Resource</th>
          {NUMERIC.map((name) => (
            <th key={name} scope="col" className={ui.numeric}>
              {name}
            </th>
          ))}
        </>
      }
      row={(item) => {
        const n = item.resource.number;
        const cases = casesHref(id, { resource: n });
        const figures: [number, string][] = [
          [item.cases, cases],
          [item.handovers_out, handoversHref(id, { from: n })],
          [item.handovers_in, handoversHref(id, { to: n })],
          [item.cases_returned_to, casesHref(id, { returned_to: n })],
          [item.cases_may_return_to, casesHref(id, { may_return_to: n })],
        ];
        return (
          <>
            <th scope="row" className={styles.name}>
              <Link href={resourceHref(id, n)}>{item.resource.label}</Link>
            </th>
            <td className={ui.numeric}>
              <Link href={cases}>{count(item.steps)}</Link>
            </td>
            <td className={ui.numeric}>{stepShare(item.steps, attributed)}</td>
            {figures.map(([value, href], index) => (
              <td key={index} className={ui.numeric}>
                <Link href={href}>{count(value)}</Link>
              </td>
            ))}
          </>
        );
      }}
    />
  );
}
