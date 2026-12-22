"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import type { VariantCase } from "@/lib/api";
import { count, instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";
import { type CaseFilter, eventsHref, filterParams, NO_FILTER, withQuery } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { ListFailure } from "./ListFailure";

const PAGE_SIZE = 100;

const OUTCOME_WORDS: Record<NonNullable<VariantCase["outcome"]>, string> = {
  selected: "selected",
  borderline: "borderline",
  without_steps: "no completed activity",
  out: "not selected",
};

/**
 * The cases behind a number, each opening its events. Give it `key={path}`: a new list
 * starts at its first page.
 */
export function CaseTable({
  path,
  datasetId,
  groupingId,
  filtered = false,
  filter = NO_FILTER,
  variantColumn = true,
}: {
  /** False where every case belongs to the variant of the page. */
  variantColumn?: boolean;
  path: string;
  datasetId: string;
  groupingId: string;
  filtered?: boolean;
  /** The reader's filter, which the link to a variant keeps. */
  filter?: CaseFilter;
}) {
  const page = usePaged<VariantCase>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The cases" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ScrollTable label="Case rows">
          <table className={ui.table} aria-busy={page.loading}>
            <thead>
              <tr>
                <th scope="col">Case</th>
                {variantColumn ? (
                  <th scope="col" className={ui.numeric}>
                    Variant
                  </th>
                ) : null}
                <th scope="col">Start</th>
                <th scope="col">End</th>
                <th scope="col" className={ui.numeric}>
                  Other events
                </th>
                <th scope="col">Recorded order</th>
                {filtered ? <th scope="col">Under the filter</th> : null}
              </tr>
            </thead>
            <tbody>
              {page.items.map((row) => (
                <tr key={row.case_id}>
                  <th scope="row" className={`${ui.mono} ${ui.nowrap}`}>
                    <Link href={eventsHref(datasetId, row.case_id)} aria-label={`Events of case ${row.case_id}`}>
                      {row.case_id}
                    </Link>
                  </th>
                  {variantColumn ? (
                    <td className={ui.numeric}>
                      {row.variant_number === null ? (
                        "none"
                      ) : (
                        <Link
                          href={withQuery(
                            `/variants/${groupingId}/variants/${row.variant_number}`,
                            filterParams(filter),
                          )}
                        >
                          {count(row.variant_number)}
                        </Link>
                      )}
                    </td>
                  ) : null}
                  <td className={`${ui.mono} ${ui.nowrap}`}>{instant(row.started_at)}</td>
                  <td className={`${ui.mono} ${ui.nowrap}`}>{instant(row.ended_at)}</td>
                  <td className={ui.numeric}>{count(row.other_events)}</td>
                  <td className={ui.nowrap}>{row.order_dependent ? "order-dependent" : ""}</td>
                  {filtered ? <td className={ui.nowrap}>{row.outcome ? OUTCOME_WORDS[row.outcome] : ""}</td> : null}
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
        noun="cases"
      />
    </>
  );
}
