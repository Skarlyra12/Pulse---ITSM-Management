"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { FormStep } from "@/lib/api";
import { STEPS_AT_ONE_INSTANT } from "@/lib/conformance";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { byInstant, FormLine } from "./FormLine";

const PAGE_SIZE = 200;

/** The whole line of one form, a page at a time above 200 steps. */
export function FormSteps({
  path,
  number,
  instants,
  steps,
}: {
  path: string;
  number: number;
  instants: number[];
  steps: number;
}) {
  const page = usePaged<FormStep>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The steps" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  let groups = byInstant(
    page.items.map((step) => step.activity),
    instants,
  );
  // An instant that the next page completes is not shown as if it were whole.
  if (page.next && groups.length > 1 && groups.at(-1)!.length < instants[groups.length - 1]!) {
    groups = groups.slice(0, -1);
  }
  return (
    <>
      {instants.some((size) => size > 1) ? <p className={ui.meta}>{STEPS_AT_ONE_INSTANT}</p> : null}
      <FormLine label={`Steps of form ${number}`} groups={groups} />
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
