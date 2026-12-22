import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ComparisonNotes, ComparisonTotals } from "@/components/variants/ComparisonFacts";
import { ComparisonSentences } from "@/components/variants/ComparisonSentences";
import { ComparisonTable } from "@/components/variants/ComparisonTable";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type VariantComparison } from "@/lib/api";
import { instant, shortHash } from "@/lib/format";
import { describeCases, type Query, readClass, toCaseFilter } from "@/lib/variants";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Comparison of variants" };

export default async function ComparisonPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  const { choice, unreadable } = readClass(await searchParams);
  const found = await apiGet<VariantComparison>(`/api/v1/variant-comparisons/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The comparison cannot be shown while the API is unavailable</p>;
  }
  const comparison = found.data;

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="comparison-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="comparison-title" className={ui.pageTitle}>
            Comparison
          </h1>
          <Link href={`/variants/${comparison.grouping_id}/compare`}>Back to compare</Link>
        </div>
        <p className={styles.lines}>
          A, {describeCases(toCaseFilter(comparison.a))}, against B, {describeCases(toCaseFilter(comparison.b))}
        </p>
        <ComparisonSentences comparison={comparison} />
        <p className={ui.meta}>
          {comparison.algorithm} {comparison.algorithm_version} · checksum {shortHash(comparison.checksum)} ·
          compared {instant(comparison.created_at)}
          {comparison.current ? "" : " · from an earlier version of this code"}
        </p>
      </section>

      <section className={ui.section} aria-labelledby="totals-title">
        <div className={ui.sectionHead}>
          <h2 id="totals-title">Both sides</h2>
        </div>
        <ComparisonTotals comparison={comparison} />
      </section>

      <section id="variants" className={ui.section} aria-labelledby="variants-title">
        <div className={ui.sectionHead}>
          <h2 id="variants-title">Variants</h2>
        </div>
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
            <p>
              <Link href={`/variant-comparisons/${comparison.id}`}>Show all classes</Link>
            </p>
          </div>
        ) : (
          <ComparisonTable comparison={comparison} choice={choice} />
        )}
      </section>

      <ComparisonNotes comparison={comparison} />
    </div>
  );
}
