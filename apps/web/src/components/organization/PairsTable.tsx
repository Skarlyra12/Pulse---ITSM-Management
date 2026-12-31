"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import type { OrganizationPair } from "@/lib/api";
import { count } from "@/lib/format";
import { casesHref, handoversHref, resourceHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

const PAGE_SIZE = 50;

/**
 * The pairs of resources with a common case. On the page of one resource, `first` is its
 * number and every row is turned so that it stands first.
 */
export function PairsTable({
  id,
  path,
  first,
  above,
}: {
  id: string;
  path: string;
  first?: number;
  above?: ReactNode;
}) {
  return (
    <PagedRows<OrganizationPair>
      path={path}
      size={PAGE_SIZE}
      noun="pairs"
      what="The pairs"
      label="Pair rows"
      above={above}
      rowKey={(item) => `${item.a.number}-${item.b.number}`}
      head={
        <>
          <th scope="col">Resource</th>
          <th scope="col">Resource</th>
          <th scope="col" className={ui.numeric}>
            From the first to the second
          </th>
          <th scope="col" className={ui.numeric}>
            From the second to the first
          </th>
          <th scope="col" className={ui.numeric}>
            Cases with both
          </th>
        </>
      }
      row={(item) => {
        const turned = first === item.b.number;
        const a = turned ? item.b : item.a;
        const b = turned ? item.a : item.b;
        const forth = turned ? item.handovers_ba : item.handovers_ab;
        const back = turned ? item.handovers_ab : item.handovers_ba;
        return (
          <>
            <th scope="row" className={styles.name}>
              <Link href={resourceHref(id, a.number)}>{a.label}</Link>
            </th>
            <td className={styles.name}>
              <Link href={resourceHref(id, b.number)}>{b.label}</Link>
            </td>
            <td className={ui.numeric}>
              <Link href={handoversHref(id, { from: a.number, to: b.number })}>{count(forth)}</Link>
            </td>
            <td className={ui.numeric}>
              <Link href={handoversHref(id, { from: b.number, to: a.number })}>{count(back)}</Link>
            </td>
            <td className={ui.numeric}>
              <Link href={casesHref(id, { resource: a.number, with: b.number })}>{count(item.cases)}</Link>
            </td>
          </>
        );
      }}
    />
  );
}
