import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CaseTable } from "@/components/variants/CaseTable";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type VariantGrouping } from "@/lib/api";
import { count } from "@/lib/format";
import {
  casesHref,
  describeFilter,
  filterParams,
  hasFilter,
  NO_FILTER,
  OUTCOMES,
  type Outcome,
  type Query,
  readFilter,
  withQuery,
} from "@/lib/variants";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases behind the variants" };

const FLAGS = [
  ["order_dependent", "Order-dependent cases", "Cases that are not order-dependent"],
  ["without_steps", "Cases without a completed activity", "Cases with a completed activity"],
  ["with_other_events", "Cases with events that are not steps", "Cases whose events are all steps"],
] as const;

const OUTCOME_TITLES: Record<Outcome, string> = {
  selected: "Selected cases",
  borderline: "Borderline cases",
  without_steps: "Cases without a completed activity",
  out: "Cases not selected",
};

/** The list parameters of the address, read as the API reads them, or the unreadable ones. */
function readList(query: Query, filtered: boolean) {
  const narrow = new URLSearchParams();
  const unreadable: string[] = [];
  const titles: string[] = [];
  const { variant, outcome } = query;
  if (variant !== undefined) {
    if (typeof variant === "string" && /^[1-9]\d{0,8}$/.test(variant)) {
      narrow.set("variant", variant);
      titles.push(`Cases of variant ${count(Number(variant))}`);
    } else unreadable.push("variant");
  }
  for (const [name, yes, no] of FLAGS) {
    const value = query[name];
    if (value === undefined) continue;
    if (value === "true" || value === "false") {
      narrow.set(name, value);
      titles.push(value === "true" ? yes : no);
    } else unreadable.push(name.replaceAll("_", " "));
  }
  if (outcome !== undefined) {
    const known = OUTCOMES.find((item) => item === outcome);
    if (known && filtered) {
      narrow.set("outcome", known);
      titles.push(OUTCOME_TITLES[known]);
    } else unreadable.push("outcome");
  }
  return { narrow, unreadable, titles };
}

export default async function VariantCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  const query = await searchParams;
  const { filter, unreadable: unreadableFilter } = readFilter(query);
  const found = await apiGet<VariantGrouping>(`/api/v1/variant-groupings/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const filtered = hasFilter(filter);
  const list = readList(query, filtered);
  const unreadable = [...unreadableFilter, ...list.unreadable];
  const apiParams = filterParams(filter);
  for (const [name, value] of list.narrow) apiParams.set(name, value);
  const path = withQuery(`/api/v1/variant-groupings/${encodeURIComponent(id)}/cases`, apiParams);

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="cases-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="cases-title" className={ui.pageTitle}>
            Cases
          </h1>
          <Link href={withQuery(`/variants/${id}`, filterParams(filter))}>Back to the variants</Link>
        </div>
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
            <p>
              <Link href={casesHref(id, NO_FILTER)}>Show all cases</Link>
            </p>
          </div>
        ) : (
          <ul className={styles.lines}>
            {list.titles.length === 0 && !filtered ? <li>All cases</li> : null}
            {list.titles.map((title) => (
              <li key={title}>{title}</li>
            ))}
            {filtered ? <li>Filter: {describeFilter(filter)}</li> : null}
          </ul>
        )}
      </section>
      {unreadable.length === 0 ? (
        <section className={ui.section} aria-labelledby="case-rows">
          <h2 id="case-rows" className={ui.visuallyHidden}>
            Case rows
          </h2>
          <CaseTable
            key={path}
            path={path}
            datasetId={found.data.dataset_id}
            groupingId={id}
            filtered={filtered}
            filter={filter}
          />
        </section>
      ) : null}
    </div>
  );
}
