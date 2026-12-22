import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { everyActivity } from "@/components/variants/activities";
import { ComparisonForm } from "@/components/variants/ComparisonForm";
import { ComparisonList } from "@/components/variants/ComparisonList";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type VariantGrouping } from "@/lib/api";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Compare variants" };

export default async function ComparePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await apiGet<VariantGrouping>(`/api/v1/variant-groupings/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>Comparisons cannot be shown while the API is unavailable</p>;
  }
  const activities = await everyActivity(id);

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="compare-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="compare-title" className={ui.pageTitle}>
            Compare
          </h1>
          <Link href={`/variants/${id}`}>Back to the variants</Link>
        </div>
        <p className={ui.body}>Two filters of the same cases. Only the cases each one selects are counted</p>
        <ComparisonForm
          groupingId={id}
          activities={(activities ?? []).filter((activity) => activity.steps > 0).map((activity) => activity.activity)}
          activitiesFailed={activities === null}
        />
      </section>
      <section className={ui.section} aria-labelledby="stored-title">
        <div className={ui.sectionHead}>
          <h2 id="stored-title">Earlier comparisons</h2>
        </div>
        <ComparisonList groupingId={id} />
      </section>
    </div>
  );
}
