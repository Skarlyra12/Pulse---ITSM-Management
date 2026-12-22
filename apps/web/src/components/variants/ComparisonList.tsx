"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import type { VariantComparisonSummary } from "@/lib/api";
import { instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";
import { describeCases, toCaseFilter } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { ListFailure } from "./ListFailure";
import styles from "./variants.module.css";

const PAGE_SIZE = 20;

/** "Cases that started … against cases that started …", from the stored definitions. */
export function question({ a, b }: Pick<VariantComparisonSummary, "a" | "b">): string {
  const first = describeCases(toCaseFilter(a));
  return `${first.charAt(0).toUpperCase()}${first.slice(1)}, against ${describeCases(toCaseFilter(b))}`;
}

/** The stored comparisons of a grouping, newest first. */
export function ComparisonList({ groupingId }: { groupingId: string }) {
  const page = usePaged<VariantComparisonSummary>(
    `/api/v1/variant-groupings/${groupingId}/comparisons`,
    PAGE_SIZE,
  );
  if (page.error && page.items.length === 0) {
    return (
      <ListFailure what="The comparisons" error={page.error} loading={page.loading} onRetry={page.loadMore} />
    );
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ul className={styles.lines} aria-label="Stored comparisons">
          {page.items.map((item) => (
            <li key={item.id}>
              <Link href={`/variant-comparisons/${item.id}`}>{question(item)}</Link>
              <span className={ui.meta}> · compared {instant(item.created_at)}</span>
            </li>
          ))}
        </ul>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="comparisons"
      />
    </>
  );
}
