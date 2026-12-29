import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Fitness } from "@/components/conformance/Fitness";
import { FormsSection } from "@/components/conformance/FormsSection";
import { LimitsReached } from "@/components/conformance/LimitsReached";
import { NotAssessed } from "@/components/conformance/NotAssessed";
import { VerdictSummary } from "@/components/conformance/VerdictSummary";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ConformanceResult, type DatasetDetail } from "@/lib/api";
import { type AddressQuery, modelHref } from "@/lib/conformance";
import { instant, shortHash } from "@/lib/format";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Conformance" };

export default async function ConformanceResultPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const query = await searchParams;
  const found = await apiGet<ConformanceResult>(`/api/v1/conformance-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The result cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const dataset = await apiGet<DatasetDetail>(`/api/v1/datasets/${result.dataset_id}`);
  if (dataset.kind === "not_found") notFound(); // deleted since the first request
  const datasetName = dataset.kind === "ok" ? `${dataset.data.name} v${dataset.data.version}` : "the dataset";
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="result-title">
        <p>
          <Link href={`/datasets/${result.dataset_id}`}>Back to the dataset</Link>
        </p>
        <h1 id="result-title" className={`${ui.pageTitle} ${styles.wrap}`}>
          <Link href={`/datasets/${result.dataset_id}`}>{datasetName}</Link> checked against{" "}
          <Link href={modelHref(result.model.id)}>{result.model.name}</Link>
        </h1>
        <p className={`${ui.meta} ${styles.wrap}`}>
          {result.algorithm} {result.algorithm_version} · checksum {shortHash(result.checksum)} · checked{" "}
          {instant(result.created_at)}
          {result.current ? "" : " · from an earlier version of this code"}
        </p>
      </section>

      <section className={ui.section} aria-labelledby="verdicts-title">
        <div className={ui.sectionHead}>
          <h2 id="verdicts-title">Verdicts</h2>
        </div>
        <VerdictSummary result={result} />
      </section>

      <section className={ui.section} aria-labelledby="fitness-title">
        <div className={ui.sectionHead}>
          <h2 id="fitness-title">Fitness</h2>
        </div>
        <Fitness result={result} />
      </section>

      <NotAssessed result={result} />
      <LimitsReached result={result} />
      <FormsSection result={result} query={query} />
    </div>
  );
}
