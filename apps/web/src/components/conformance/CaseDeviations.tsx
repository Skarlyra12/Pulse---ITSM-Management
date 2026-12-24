"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { Deviation } from "@/lib/api";
import { caseDeviationSentence, ONE_EXPLANATION, SHARED_INSTANT } from "@/lib/conformance";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

const PAGE_SIZE = 100;

/** The deviations of one case, each with the record it names. */
export function CaseDeviations({ path, shared }: { path: string; shared: boolean }) {
  const page = usePaged<Deviation>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The deviations" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <>
          <ul className={styles.lines} role="list" aria-label="Deviations of this case">
            {page.items.map((deviation) => (
              <li key={deviation.place}>{caseDeviationSentence(deviation)}</li>
            ))}
          </ul>
          <p className={ui.body}>{ONE_EXPLANATION}</p>
          {shared ? <p className={ui.body}>{SHARED_INSTANT}</p> : null}
        </>
      ) : null}
      {page.items.length === 0 || page.next || page.loading || page.error ? (
        <PagedFooter
          shown={page.items.length}
          next={page.next}
          loading={page.loading}
          error={page.error}
          pageSize={PAGE_SIZE}
          onMore={page.loadMore}
          noun="deviations"
        />
      ) : null}
    </>
  );
}
