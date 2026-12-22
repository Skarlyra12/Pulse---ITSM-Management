"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import type { RankedVariant, VariantRankingPage } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count } from "@/lib/format";
import {
  type CaseFilter,
  casesHref,
  filterParams,
  hasFilter,
  variantShare,
  withQuery,
} from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { ListFailure } from "./ListFailure";
import { TraceLine } from "./TraceLine";
import styles from "./variants.module.css";

const PAGE_SIZE = 50;
const SHOWN_STEPS = 12;

type Head = Omit<VariantRankingPage, "items" | "next_cursor">;
type Loaded = {
  key: string | null;
  head: Head | null;
  items: RankedVariant[];
  next: string | null;
  error: string | null;
};

/** Keyset pages of the ranking, with the totals that every page repeats. */
function useRanking(path: string) {
  const [after, setAfter] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<Loaded>({ key: null, head: null, items: [], next: null, error: null });
  const key = `${path}|${after ?? ""}|${attempt}`;

  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
    if (after) params.set("cursor", after);
    callApi<VariantRankingPage>(`${path}${path.includes("?") ? "&" : "?"}${params}`)
      .then(({ items, next_cursor, ...head }) => {
        if (cancelled) return;
        setLoaded((previous) => ({
          key,
          head,
          items: after ? [...previous.items, ...items] : items,
          next: next_cursor,
          error: null,
        }));
      })
      .catch((problem: unknown) => {
        if (cancelled) return;
        const message = problem instanceof ApiProblem ? problem.message : "The request could not be sent.";
        setLoaded((previous) => ({ ...previous, key, error: message }));
      });
    return () => {
      cancelled = true;
    };
  }, [path, after, key]);

  return {
    ...loaded,
    loading: loaded.key !== key,
    loadMore: () => {
      if (loaded.error) setAttempt((n) => n + 1);
      else if (loaded.next) setAfter(loaded.next);
    },
  };
}

/** The ranking of a grouping under a filter. Give it a key that changes with the filter. */
export function Ranking({
  groupingId,
  filter,
  onClear,
  onStatus,
}: {
  groupingId: string;
  filter: CaseFilter;
  onClear: () => void;
  /** What to announce. The live region belongs to the caller, so that it outlives a filter. */
  onStatus: (message: string) => void;
}) {
  const path = withQuery(`/api/v1/variant-groupings/${groupingId}/variants`, filterParams(filter));
  const ranking = useRanking(path);
  const { head, items } = ranking;
  const filtered = hasFilter(filter);
  const emptyText = filtered
    ? "No case is selected by this filter"
    : "No case has a completed activity, so there are no variants";

  // Without a filter nothing was selected.
  const counted = filtered ? "Selected cases" : "Cases";
  let message = "";
  if (!head) {
    if (ranking.error && !ranking.loading) message = `The ranking could not be loaded: ${ranking.error}`;
  } else if (head.variants === 0) {
    message = `${counted}: 0. ${emptyText}`;
  } else {
    const { selected, borderline } = head.totals;
    message = `${counted}: ${count(selected)}${borderline > 0 ? `, borderline: ${count(borderline)}` : ""}`;
  }
  useEffect(() => onStatus(message), [message, onStatus]);

  if (!head) {
    return ranking.error ? (
      <ListFailure
        what="The ranking"
        error={ranking.error}
        loading={ranking.loading}
        onRetry={ranking.loadMore}
        announce={false}
      />
    ) : (
      <p className={ui.meta}>Loading the ranking</p>
    );
  }

  const totals = head.totals;
  const all = totals.selected + totals.borderline + totals.without_steps + totals.out;
  const ordered = items.some((item) => item.order_dependent_cases > 0);

  return (
    <>
      {filtered ? (
        <div className={ui.actions}>
          <p>
            <Link href={casesHref(groupingId, filter, { outcome: "selected" })}>{count(totals.selected)}</Link> of{" "}
            <Link href={casesHref(groupingId, { from: null, to: null, starts_with: [], ends_with: [] })}>
              {count(all)}
            </Link>{" "}
            cases selected
            {totals.borderline > 0 ? (
              <>
                ,{" "}
                <Link href={casesHref(groupingId, filter, { outcome: "borderline" })}>
                  {count(totals.borderline)} borderline
                </Link>
              </>
            ) : null}
            {totals.without_steps > 0 ? (
              <>
                ,{" "}
                <Link href={casesHref(groupingId, filter, { outcome: "without_steps" })}>
                  {count(totals.without_steps)} without a completed activity
                </Link>
              </>
            ) : null}
          </p>
          <button type="button" className={ui.button} onClick={onClear}>
            Clear the filter
          </button>
        </div>
      ) : null}

      {head.variants > 0 ? (
        <p className={ui.body}>
          {count(head.variants_for_80_percent)} of {count(head.variants)}{" "}
          {head.variants === 1 ? "variant covers" : "variants cover"} 80% of {filtered ? "the selected cases" : "these cases"}
        </p>
      ) : (
        <p className={ui.summary}>{emptyText}</p>
      )}

      {items.length > 0 ? (
        <ScrollTable label="Variant ranking">
          <table className={`${ui.table} ${styles.ranking}`} role="table" aria-busy={ranking.loading}>
            <thead role="rowgroup">
              <tr role="row">
                <th scope="col" role="columnheader" className={ui.numeric}>
                  Rank
                </th>
                <th scope="col" role="columnheader">
                  Variant
                </th>
                <th scope="col" role="columnheader" className={ui.numeric}>
                  Cases
                </th>
                <th scope="col" role="columnheader" className={ui.numeric}>
                  Share of {count(totals.selected)}
                </th>
                {ordered ? (
                  <th scope="col" role="columnheader" className={ui.numeric}>
                    Order-dependent cases
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {items.map((item) => {
                const { number, step_count: steps, first_steps: names } = item.variant;
                const href = withQuery(`/variants/${groupingId}/variants/${number}`, filterParams(filter));
                const narrow: Record<string, string | number> = { variant: number };
                if (filtered) narrow.outcome = "selected";
                const shown = names.slice(0, SHOWN_STEPS);
                return (
                  <tr key={number} role="row">
                    <td role="cell" className={ui.numeric}>
                      <span className={styles.label}>Rank</span>
                      {item.tied ? "=" : ""}
                      {count(item.rank)}
                    </td>
                    <th scope="row" role="rowheader" className={styles.traceColumn}>
                      <span className={styles.variantCell}>
                        <Link href={href}>Variant {count(number)}</Link>
                        {item.order_dependent_cases > 0 ? <span className={styles.recorded}>Recorded as</span> : null}
                        <TraceLine
                          label={`Steps of variant ${number}`}
                          steps={shown}
                          hidden={steps - shown.length}
                          moreHref={href}
                        />
                      </span>
                    </th>
                    <td role="cell" className={ui.numeric}>
                      <span className={styles.label}>Cases</span>
                      <Link href={casesHref(groupingId, filter, narrow)}>{count(item.cases)}</Link>
                    </td>
                    <td role="cell" className={ui.numeric}>
                      <span className={styles.label}>Share of {count(totals.selected)}</span>
                      {variantShare(item.cases, totals.selected)}
                    </td>
                    {ordered ? (
                      <td role="cell" className={ui.numeric}>
                        {item.order_dependent_cases > 0 ? (
                          <>
                            <span className={styles.label}>Order-dependent cases</span>
                            <Link href={casesHref(groupingId, filter, { ...narrow, order_dependent: "true" })}>
                              {count(item.order_dependent_cases)}
                            </Link>
                          </>
                        ) : null}
                      </td>
                    ) : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      {head.variants > 0 || ranking.error ? (
        <PagedFooter
          shown={items.length}
          next={ranking.next}
          loading={ranking.loading}
          error={ranking.error}
          pageSize={PAGE_SIZE}
          onMore={ranking.loadMore}
          noun="variants"
        />
      ) : null}
    </>
  );
}
