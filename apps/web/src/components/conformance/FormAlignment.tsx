"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { AlignmentMove } from "@/lib/api";
import { deviationSentences, ONE_EXPLANATION, SHARED_INSTANT } from "@/lib/conformance";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { AlignmentLine } from "./FormLine";
import styles from "./conformance.module.css";
import { useLoadToShow } from "./useLoadToShow";

const PAGE_SIZE = 500;

/**
 * The moves that can be drawn while a next page exists: an instant that the next page
 * completes is held back, with every move after it.
 */
function whole(moves: AlignmentMove[], instants: number[]): AlignmentMove[] {
  const last = moves.findLast((move) => move.instant !== null)?.instant;
  if (last === undefined || last === null) return moves;
  const loaded = moves.filter((move) => move.instant === last).length;
  return loaded < instants[last - 1]! ? moves.slice(0, moves.findIndex((move) => move.instant === last)) : moves;
}

/** One explanation of a deviating form: the line of moves, the deviations, what it is not. */
export function FormAlignment({ path, number, instants }: { path: string; number: number; instants: number[] }) {
  const page = usePaged<AlignmentMove>(path, PAGE_SIZE);
  const shared = instants.some((size) => size > 1);
  const drawn = page.next ? whole(page.items, instants) : page.items;
  const unfinished = useLoadToShow(page, drawn.length);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The alignment" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  const deviations = deviationSentences(page.items, !page.next);
  return (
    <>
      {page.items.length > 0 ? (
        <>
          <AlignmentLine label={`Alignment of form ${number}`} moves={drawn} />
          <ul className={styles.lines} role="list" aria-label={`Deviations of form ${number}`}>
            {deviations.map((deviation) => (
              <li key={deviation.place}>{deviation.words}</li>
            ))}
          </ul>
          <p className={ui.body}>{ONE_EXPLANATION}</p>
          {shared ? <p className={ui.body}>{SHARED_INSTANT}</p> : null}
        </>
      ) : null}
      {/* Always there: its live region announces the loaded page. */}
      <PagedFooter
        shown={drawn.length}
        next={page.next}
        loading={page.loading || unfinished}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="moves"
      />
    </>
  );
}
