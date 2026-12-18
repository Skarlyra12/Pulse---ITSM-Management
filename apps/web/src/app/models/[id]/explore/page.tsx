import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { projectionLabel } from "@/components/ActivityName";
import { Explorer } from "@/components/explorer/Explorer";
import styles from "@/components/explorer/explorer.module.css";
import { apiGet, type DatasetDetail, type ProcessModel } from "@/lib/api";
import { shortHash } from "@/lib/format";
import { mainThreadBudgetFromEnv } from "@/lib/layout-budget";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Process explorer" };

export default async function ExplorePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = await apiGet<ProcessModel>(`/api/v1/models/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The model cannot be explored while the API is unavailable</p>;
  }
  const model = result.data;
  const dataset = await apiGet<DatasetDetail>(`/api/v1/datasets/${model.dataset_id}`);
  return (
    <div className={styles.page}>
      <section className={ui.section} aria-labelledby="explorer-title">
        <div className={ui.sectionHead}>
          <h1 id="explorer-title" className={ui.pageTitle}>
            Process explorer
          </h1>
          <span className={ui.actions}>
            <Link href={`/models/${model.id}`}>Model tables</Link>
            <Link href={`/models/${model.id}/analytics`}>Performance analytics</Link>
            {dataset.kind === "ok" ? (
              <Link href={`/datasets/${model.dataset_id}`}>
                {dataset.data.name} v{dataset.data.version}
              </Link>
            ) : null}
          </span>
        </div>
        <p className={ui.meta}>
          Directly-follows graph · nodes: {projectionLabel(model.config)} · {model.algorithm}{" "}
          {model.algorithm_version} · checksum {shortHash(model.checksum)}
        </p>
      </section>
      <Suspense fallback={<p className={ui.meta}>Loading the explorer</p>}>
        <Explorer modelId={model.id} mainThreadBudget={mainThreadBudgetFromEnv(process.env)} />
      </Suspense>
    </div>
  );
}
