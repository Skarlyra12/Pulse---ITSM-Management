import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CaseTable } from "@/components/variants/CaseTable";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type VariantComparison, type VariantGrouping } from "@/lib/api";
import { count } from "@/lib/format";
import { describeCases, type Query, type Side, SIDES, toCaseFilter } from "@/lib/variants";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases of a comparison" };

const TITLES: Record<Side, string> = {
  a: "Cases selected by A",
  b: "Cases selected by B",
  both: "Cases selected on both sides",
  neither: "Cases selected on neither side",
  borderline_a: "Borderline cases of A",
  borderline_b: "Borderline cases of B",
  without_steps_a: "Cases of A without a completed activity",
  without_steps_b: "Cases of B without a completed activity",
  out_a: "Cases not selected by A",
  out_b: "Cases not selected by B",
};

/** The list parameters of the address, read as the API reads them, or the unreadable ones. */
function readList(query: Query) {
  const params = new URLSearchParams();
  const unreadable: string[] = [];
  const titles: string[] = [];
  const { side, variant, order_dependent: dependent } = query;
  const known = SIDES.find((item) => item === side);
  if (known) {
    params.set("side", known);
    titles.push(TITLES[known]);
  } else unreadable.push("side");
  if (variant !== undefined) {
    if (typeof variant === "string" && /^[1-9]\d{0,8}$/.test(variant)) {
      params.set("variant", variant);
      titles.push(`In variant ${count(Number(variant))}`);
    } else unreadable.push("variant");
  }
  if (dependent !== undefined) {
    if (dependent === "true" || dependent === "false") {
      params.set("order_dependent", dependent);
      titles.push(dependent === "true" ? "Order-dependent cases" : "Cases that are not order-dependent");
    } else unreadable.push("order dependent");
  }
  return { params, unreadable, titles };
}

export default async function ComparisonCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  const list = readList(await searchParams);
  const unavailable = <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  const found = await apiGet<VariantComparison>(`/api/v1/variant-comparisons/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") return unavailable;
  const comparison = found.data;
  const grouping = await apiGet<VariantGrouping>(`/api/v1/variant-groupings/${comparison.grouping_id}`);
  if (grouping.kind === "not_found") notFound();
  if (grouping.kind === "unreachable") return unavailable;
  const path = `/api/v1/variant-comparisons/${encodeURIComponent(id)}/cases?${list.params}`;

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="cases-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="cases-title" className={ui.pageTitle}>
            Cases
          </h1>
          <Link href={`/variant-comparisons/${comparison.id}`}>Back to the comparison</Link>
        </div>
        {list.unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {list.unreadable.join(" and ")}</p>
          </div>
        ) : (
          <ul className={styles.lines}>
            {list.titles.map((title) => (
              <li key={title}>{title}</li>
            ))}
            <li>A: {describeCases(toCaseFilter(comparison.a))}</li>
            <li>B: {describeCases(toCaseFilter(comparison.b))}</li>
          </ul>
        )}
      </section>
      {list.unreadable.length === 0 ? (
        <section className={ui.section} aria-labelledby="case-rows">
          <h2 id="case-rows" className={ui.visuallyHidden}>
            Case rows
          </h2>
          <CaseTable
            key={path}
            path={path}
            datasetId={grouping.data.dataset_id}
            groupingId={comparison.grouping_id}
            variantColumn={!list.params.has("variant")}
          />
        </section>
      ) : null}
    </div>
  );
}
