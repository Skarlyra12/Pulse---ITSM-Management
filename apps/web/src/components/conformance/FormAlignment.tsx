"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { AlignmentMove } from "@/lib/api";
import { deviationSentences, ONE_EXPLANATION, SHARED_INSTANT } from "@/lib/conformance";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { AlignmentLine } from "./FormLine";
import styles from "./conformance.module.css";

const PAGE_SIZE = 500;

/** One explanation of a deviating form: the line of moves, the deviations, what it is not. */
export function FormAlignment({ path, number, shared }: { path: string; number: number; shared: boolean }) {
  const page = usePaged<AlignmentMove>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The alignment" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  // The activities of the steps that the loaded moves read, for "the second Resolve".
  const read = page.items.filter((move) => move.kind !== "missing").map((move) => move.activity);
  const deviations = deviationSentences(page.items, read, !page.next);
  return (
    <>
      {page.items.length > 0 ? (
        <>
          <AlignmentLine label={`Alignment of form ${number}`} moves={page.items} />
          <ul className={styles.lines} role="list" aria-label={`Deviations of form ${number}`}>
            {deviations.map((deviation) => (
              <li key={deviation.place}>{deviation.words}</li>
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
          noun="moves"
        />
      ) : null}
    </>
  );
}
