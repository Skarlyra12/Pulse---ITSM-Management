"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import type { VariantRef } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";
import { casesHref, NO_FILTER } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import type { Reason } from "./clusters";
import { ListFailure } from "./ListFailure";
import { VariantLine } from "./VariantLine";
import styles from "./variants.module.css";

const PAGE_SIZE = 50;

const TITLES: Record<Reason, string> = {
  too_rare: "Left out as rare",
  too_long: "Left out as long",
  alone: "Left alone",
};

/** The variants that do not take part for one reason. */
export function LeftOut({
  groupingId,
  clusteringId,
  reason,
  recorded,
}: {
  groupingId: string;
  clusteringId: string;
  reason: Reason;
  recorded: boolean;
}) {
  const page = usePaged<VariantRef>(
    `/api/v1/variant-clusterings/${clusteringId}/excluded?reason=${reason}`,
    PAGE_SIZE,
  );
  const title = TITLES[reason];
  return (
    <section id={`left-out-${reason}`} className={ui.section} aria-labelledby={`left-out-${reason}-title`}>
      <div className={ui.sectionHead}>
        <h2 id={`left-out-${reason}-title`}>{title}</h2>
      </div>
      {page.error && page.items.length === 0 ? (
        <ListFailure what="These variants" error={page.error} loading={page.loading} onRetry={page.loadMore} />
      ) : (
        <>
          {page.items.length > 0 ? (
            <ul className={styles.groups} role="list" aria-label={title}>
              {page.items.map((variant) => (
                <li key={variant.number} className={styles.group}>
                  <p>
                    <Link href={`/variants/${groupingId}/variants/${variant.number}`}>
                      Variant {count(variant.number)}
                    </Link>
                    {" · "}
                    <Link href={casesHref(groupingId, NO_FILTER, { variant: variant.number })}>
                      {counted(variant.cases, "case")}
                    </Link>
                  </p>
                  <VariantLine groupingId={groupingId} variant={variant} recorded={recorded} />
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
            noun="variants"
          />
        </>
      )}
    </section>
  );
}
