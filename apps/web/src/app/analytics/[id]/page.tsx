import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import styles from "@/components/analytics/analytics.module.css";
import { MetricPanel } from "@/components/analytics/MetricPanel";
import { completionPolicy, resourcePolicy } from "@/components/analytics/text";
import { type AnalyticsResult, apiGet, type DatasetDetail } from "@/lib/api";
import { count, instant, share, shortHash } from "@/lib/format";

import ui from "../../ui.module.css";
import { ActivityMetrics } from "./ActivityMetrics";
import { BottleneckList } from "./BottleneckList";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Performance analytics result" };

export default async function AnalyticsResultPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await apiGet<AnalyticsResult>(`/api/v1/analytics/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The result cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const dataset = await apiGet<DatasetDetail>(`/api/v1/datasets/${result.dataset_id}`);
  const s = result.summary;
  const edges = result.histogram_edges_us;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="result-title">
        <div className={ui.sectionHead}>
          <h1 id="result-title" className={ui.pageTitle}>
            Performance analytics
          </h1>
          <span className={ui.actions}>
            <Link href={`/models/${result.model_id}/explore?measure=time&analytics=${result.id}`} className={ui.buttonPrimary}>
              Explore with time
            </Link>
            <Link href={`/models/${result.model_id}/analytics`}>All results of the model</Link>
            {dataset.kind === "ok" ? (
              <Link href={`/datasets/${result.dataset_id}`}>
                {dataset.data.name} v{dataset.data.version}
              </Link>
            ) : null}
          </span>
        </div>
        <p className={styles.policy}>
          {completionPolicy(result.config)}. {resourcePolicy(result.config)}.
        </p>
        <dl className={ui.facts}>
          <div>
            <dt>Cases</dt>
            <dd>{count(s.cases)}</dd>
          </div>
          <div>
            <dt>Complete</dt>
            <dd>{count(s.completeness.complete)}</dd>
          </div>
          <div>
            <dt>Open</dt>
            <dd>{count(s.completeness.open)}</dd>
          </div>
          <div>
            <dt>Missing start</dt>
            <dd>{count(s.completeness.missing_start)}</dd>
          </div>
          <div>
            <dt>Undetermined</dt>
            <dd>{count(s.completeness.undetermined)}</dd>
          </div>
          <div>
            <dt>Cases with rework</dt>
            <dd>
              {count(s.rework.cases_with_rework)}{" "}
              <span className={ui.meta}>({share(s.rework.cases_with_rework, s.cases)})</span>
            </dd>
          </div>
        </dl>
        <div className={ui.actions}>
          <Link href={`/analytics/${result.id}/cases`}>Every case and its span</Link>
          <Link href={`/analytics/${result.id}/cases?rework=true`}>Cases with rework</Link>
        </div>
      </section>

      <section className={ui.section} aria-labelledby="throughput-title">
        <div className={ui.sectionHead}>
          <h2 id="throughput-title">Case throughput</h2>
          <span className={ui.meta}>first to last event of each complete case</span>
        </div>
        <MetricPanel metric={result.case_throughput} unit="cases" edges={edges} label="Case throughput" />
      </section>

      <section className={ui.section} aria-labelledby="span-title">
        <div className={ui.sectionHead}>
          <h2 id="span-title">Observed case span</h2>
          <span className={ui.meta}>every case with two events or more; open cases may continue after the log ends</span>
        </div>
        <MetricPanel metric={result.observed_span} unit="cases" edges={edges} label="Observed case span" />
      </section>

      <BottleneckList resultId={result.id} />

      <ActivityMetrics resultId={result.id} />

      <section className={ui.section} aria-labelledby="coverage-title">
        <div className={ui.sectionHead}>
          <h2 id="coverage-title">What the events support</h2>
        </div>
        <ul className={ui.body}>
          <li>
            {count(s.adjacent_pairs)} pairs of consecutive events; {count(s.zero_elapsed_pairs)} at the same instant
          </li>
          <li>
            {count(s.events_at_shared_instants)} events share their case and timestamp with another: their order is
            the order of the source records, not an observed one
          </li>
          <li>{count(s.duplicate_looking_events)} events look like duplicates of another, and were kept as imported</li>
          <li>{count(s.single_event_cases)} cases have a single event: no span to measure</li>
          <li>
            Lifecycle: {count(s.lifecycle.recorded_activities)} activities with start events;{" "}
            {count(s.lifecycle.paired)} executions paired, {count(s.lifecycle.missing_start)} completes without a
            start, {count(s.lifecycle.missing_complete)} starts never completed, {count(s.lifecycle.ambiguous)}{" "}
            events left unpaired as ambiguous
          </li>
        </ul>
        <p className={ui.meta}>
          {result.algorithm} {result.algorithm_version} · times in whole microseconds, UTC · quantiles by linear
          interpolation, rounded half to even · checksum {shortHash(result.checksum)} · computed{" "}
          {instant(result.created_at)}
        </p>
      </section>
    </div>
  );
}
