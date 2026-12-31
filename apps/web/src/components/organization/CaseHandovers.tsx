"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { Handover } from "@/lib/api";
import { handoverLine } from "@/lib/organization";
import { usePaged } from "@/lib/usePaged";

import styles from "./organization.module.css";

const PAGE_SIZE = 100;

/** The handovers of one case, each as a line with its two records and labels. */
export function CaseHandovers({ id, caseId }: { id: string; caseId: string }) {
  const query = new URLSearchParams({ case_id: caseId });
  const page = usePaged<Handover>(`/api/v1/organization-results/${id}/handovers?${query}`, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The handovers" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ol className={styles.lines} aria-label="Handovers of this case">
          {page.items.map((item) => (
            <li key={item.place}>{handoverLine(item)}</li>
          ))}
        </ol>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="handovers"
      />
    </>
  );
}
