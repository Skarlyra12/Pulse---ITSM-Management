import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CaseTable } from "@/components/variants/CaseTable";
import styles from "@/components/variants/variants.module.css";
import { VariantSteps } from "@/components/variants/VariantSteps";
import { apiGet, type Variant, type VariantGrouping } from "@/lib/api";
import { count, counted } from "@/lib/format";
import {
  casesHref,
  filterParams,
  NO_FILTER,
  type Query,
  readFilter,
  variantShare,
  withQuery,
} from "@/lib/variants";

import ui from "../../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Variant" };

export default async function VariantPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string; number: string }>;
  searchParams: Promise<Query>;
}) {
  const { id, number } = await params;
  // The ranking's filter is not applied here; it is carried, so that the way back keeps it.
  const read = readFilter(await searchParams);
  const filter = read.unreadable.length === 0 ? read.filter : NO_FILTER;
  const base = `/api/v1/variant-groupings/${encodeURIComponent(id)}`;
  const [grouping, found] = await Promise.all([
    apiGet<VariantGrouping>(base),
    apiGet<Variant>(`${base}/variants/${encodeURIComponent(number)}`),
  ]);
  if (grouping.kind === "not_found" || found.kind === "not_found") notFound();
  if (grouping.kind === "unreachable" || found.kind === "unreachable") {
    return <p className={ui.summary}>The variant cannot be shown while the API is unavailable</p>;
  }
  const variant = found.data;
  const casesPath = `${base}/cases?variant=${variant.number}`;

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="variant-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="variant-title" className={ui.pageTitle}>
            Variant {count(variant.number)}
          </h1>
          <Link href={withQuery(`/variants/${id}`, filterParams(filter))}>Back to the variants</Link>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Rank</dt>
            <dd>
              {variant.tied ? "=" : ""}
              {count(variant.rank)}
            </dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>
              <Link href={casesHref(id, NO_FILTER, { variant: variant.number })}>{count(variant.cases)}</Link>
            </dd>
          </div>
          <div>
            <dt>Share of {count(variant.cases_with_steps)}</dt>
            <dd>{variantShare(variant.cases, variant.cases_with_steps)}</dd>
          </div>
          <div>
            <dt>Steps</dt>
            <dd>{count(variant.step_count)}</dd>
          </div>
        </dl>
        <p className={ui.meta}>Counted over all cases with a completed activity, without a filter</p>
      </section>

      <section className={ui.section} aria-labelledby="steps-title">
        <div className={ui.sectionHead}>
          <h2 id="steps-title">{variant.order_dependent_cases > 0 ? "Recorded as" : "Steps"}</h2>
        </div>
        {variant.order_dependent_cases > 0 ? (
          <p className={ui.body}>
            <Link href={casesHref(id, NO_FILTER, { variant: variant.number, order_dependent: "true" })}>
              {counted(variant.order_dependent_cases, "order-dependent case")}
            </Link>
            : another order in the source file could put {variant.order_dependent_cases === 1 ? "it" : "them"} in
            another variant
          </p>
        ) : null}
        <VariantSteps groupingId={id} number={variant.number} steps={variant.step_count} />
      </section>

      {variant.repeated.length > 0 ? (
        <section className={ui.section} aria-labelledby="repeated-title">
          <div className={ui.sectionHead}>
            <h2 id="repeated-title">Activities that repeat</h2>
          </div>
          <ul className={styles.lines}>
            {variant.repeated.map((item) => (
              <li key={item.activity}>
                {item.activity}: {counted(item.times, "time")}
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section className={ui.section} aria-labelledby="cases-title">
        <div className={ui.sectionHead}>
          <h2 id="cases-title">Cases</h2>
        </div>
        <CaseTable
          key={casesPath}
          path={casesPath}
          datasetId={grouping.data.dataset_id}
          groupingId={id}
          variantColumn={false}
        />
      </section>
    </div>
  );
}
