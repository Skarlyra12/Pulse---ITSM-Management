"use client";

import { PagedFooter } from "@/components/PagedFooter";
import type { VariantStep } from "@/lib/api";
import { usePaged } from "@/lib/usePaged";

import { ListFailure } from "./ListFailure";
import { TraceLine } from "./TraceLine";

const PAGE_SIZE = 200;

/** The whole trace line of one variant, a page at a time above 200 steps. */
export function VariantSteps({
  groupingId,
  number,
  steps,
}: {
  groupingId: string;
  number: number;
  steps: number;
}) {
  const page = usePaged<VariantStep>(`/api/v1/variant-groupings/${groupingId}/variants/${number}/steps`, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The steps" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      <TraceLine label={`Steps of variant ${number}`} steps={page.items.map((step) => step.activity)} />
      {steps > PAGE_SIZE || page.loading || page.error ? (
        <PagedFooter
          shown={page.items.length}
          next={page.next}
          loading={page.loading}
          error={page.error}
          pageSize={PAGE_SIZE}
          onMore={page.loadMore}
          noun="steps"
        />
      ) : null}
    </>
  );
}
