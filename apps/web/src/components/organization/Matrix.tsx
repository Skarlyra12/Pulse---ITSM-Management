"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import type { OrganizationPairPage, OrganizationResourcePage, ResourceRef } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count } from "@/lib/format";
import { handoversHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

type Loaded = { resources: ResourceRef[]; handovers: Map<string, number> };

/**
 * One row and one column for each resource, from the row to the column. It is asked for only
 * of a result of at most 12 resources, so one page of each list holds all of it (66 pairs).
 * The order is that of the resource numbers, which is no count.
 */
export function Matrix({ id }: { id: string }) {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<{ attempt: number; data?: Loaded; error?: string }>({ attempt: -1 });

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      callApi<OrganizationResourcePage>(`/api/v1/organization-results/${id}/resources?limit=100`),
      callApi<OrganizationPairPage>(`/api/v1/organization-results/${id}/pairs?limit=100`),
    ])
      .then(([resources, pairs]) => {
        if (cancelled) return;
        const handovers = new Map<string, number>();
        for (const pair of pairs.items) {
          handovers.set(`${pair.a.number}-${pair.b.number}`, pair.handovers_ab);
          handovers.set(`${pair.b.number}-${pair.a.number}`, pair.handovers_ba);
        }
        const found = resources.items.map((item) => item.resource).sort((x, y) => x.number - y.number);
        setLoaded({ attempt, data: { resources: found, handovers } });
      })
      .catch((problem: unknown) => {
        if (cancelled) return;
        const error = problem instanceof ApiProblem ? problem.message : "This table could not be loaded.";
        setLoaded({ attempt, error });
      });
    return () => {
      cancelled = true;
    };
  }, [id, attempt]);

  if (loaded.error !== undefined && loaded.attempt === attempt) {
    return (
      <ListFailure
        what="The matrix"
        error={loaded.error}
        loading={false}
        retryName="Try again to load the matrix"
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  }
  if (!loaded.data) {
    return (
      <p className={ui.meta} aria-live="polite">
        Loading the matrix
      </p>
    );
  }
  const { resources, handovers } = loaded.data;
  return (
    <ScrollTable label="Handover matrix">
      <table className={`${ui.table} ${styles.matrix}`}>
        <caption className={ui.visuallyHidden}>Handovers from the resource of the row to that of the column</caption>
        <thead>
          <tr>
            <th scope="col">From, then To</th>
            {resources.map((resource) => (
              <th key={resource.number} scope="col" className={ui.numeric}>
                {resource.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {resources.map((from) => (
            <tr key={from.number}>
              <th scope="row" className={styles.name}>
                {from.label}
              </th>
              {resources.map((to) => {
                const n = from.number === to.number ? undefined : (handovers.get(`${from.number}-${to.number}`) ?? 0);
                return (
                  <td key={to.number} className={ui.numeric}>
                    {n === undefined ? null : n > 0 ? (
                      <Link href={handoversHref(id, { from: from.number, to: to.number })}>{count(n)}</Link>
                    ) : (
                      <span className={ui.visuallyHidden}>no handover</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollTable>
  );
}
