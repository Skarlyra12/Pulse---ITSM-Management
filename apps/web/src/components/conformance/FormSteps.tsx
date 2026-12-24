"use client";

import { PagedFooter } from "@/components/PagedFooter";
import { ListFailure } from "@/components/variants/ListFailure";
import type { FormStep } from "@/lib/api";
import { STEPS_AT_ONE_INSTANT } from "@/lib/conformance";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { byInstant, FormLine } from "./FormLine";
import { useLoadToShow } from "./useLoadToShow";

const PAGE_SIZE = 200;

/** The whole line of one form, a page at a time above 200 steps. */
export function FormSteps({
  path,
  number,
  instants,
}: {
  path: string;
  number: number;
  instants: number[];
}) {
  const page = usePaged<FormStep>(path, PAGE_SIZE);
  let groups = byInstant(
    page.items.map((step) => step.activity),
    instants,
  );
  // An instant that the next page completes is not shown as if it were whole.
  if (page.next && groups.length > 0 && groups.at(-1)!.length < instants[groups.length - 1]!) {
    groups = groups.slice(0, -1);
  }
  const shown = groups.reduce((sum, group) => sum + group.length, 0);
  const unfinished = useLoadToShow(page, shown);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The steps" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {instants.some((size) => size > 1) ? <p className={ui.meta}>{STEPS_AT_ONE_INSTANT}</p> : null}
      <FormLine label={`Steps of form ${number}`} groups={groups} />
      {/* Always there: its live region announces the loaded page. */}
      <PagedFooter
        shown={shown}
        next={page.next}
        loading={page.loading || unfinished}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="steps"
      />
    </>
  );
}
