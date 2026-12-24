"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { ConformanceResultSummary } from "@/lib/api";
import { resultHref, summaryWords } from "@/lib/conformance";
import { instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import styles from "./conformance.module.css";

const PAGE_SIZE = 50;

/** The stored results that name a model. */
export function ModelResults({ modelId }: { modelId: string }) {
  const page = usePaged<ConformanceResultSummary>(`/api/v1/reference-models/${modelId}/conformance`, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The results" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ul className={styles.lines} role="list" aria-label="Results that use this model" aria-busy={page.loading}>
          {page.items.map((result) => (
            <li key={result.id}>
              <Link href={resultHref(result.id)}>Result of {instant(result.created_at)}</Link>
              {result.current ? "" : " (older version)"}: {summaryWords(result)}.{" "}
              <Link href={`/datasets/${result.dataset_id}`} aria-label={`Dataset of the result of ${instant(result.created_at)}`}>
                Dataset
              </Link>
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
        noun="results"
      />
    </>
  );
}
