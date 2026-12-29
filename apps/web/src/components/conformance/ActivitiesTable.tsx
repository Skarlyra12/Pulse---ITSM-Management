"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import type { ConformanceActivity } from "@/lib/api";
import { casesHref } from "@/lib/conformance";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

const PAGE_SIZE = 100;

export function ActivitiesTable({ resultId, path }: { resultId: string; path: string }) {
  const page = usePaged<ConformanceActivity>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The activities" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ScrollTable label="Activity rows">
          <table className={`${ui.table} ${styles.figures}`} aria-busy={page.loading}>
            <thead>
              <tr>
                <th scope="col">Activity</th>
                <th scope="col" className={ui.numeric}>
                  Steps
                </th>
                <th scope="col" className={ui.numeric}>
                  Extra
                </th>
                <th scope="col" className={ui.numeric}>
                  Cases with an extra step
                </th>
                <th scope="col" className={ui.numeric}>
                  Missing
                </th>
                <th scope="col" className={ui.numeric}>
                  Cases with a missing step
                </th>
                <th scope="col">Note</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((row) => (
                <tr key={row.number}>
                  <th scope="row" className={styles.name}>
                    {row.activity}
                  </th>
                  <td className={ui.numeric}>{count(row.steps)}</td>
                  <td className={ui.numeric}>{count(row.extra)}</td>
                  <td className={ui.numeric}>
                    <Link href={casesHref(resultId, { activity: row.activity, kind: "extra" })}>
                      {count(row.extra_cases)}
                    </Link>
                  </td>
                  <td className={ui.numeric}>{count(row.missing)}</td>
                  <td className={ui.numeric}>
                    <Link href={casesHref(resultId, { activity: row.activity, kind: "missing" })}>
                      {count(row.missing_cases)}
                    </Link>
                  </td>
                  <td>{!row.in_model ? "not in the model" : row.steps === 0 ? "never in the log" : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="activities"
      />
    </>
  );
}
