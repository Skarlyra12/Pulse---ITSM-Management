import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActivityName } from "@/components/ActivityName";
import { MetricPanel } from "@/components/analytics/MetricPanel";
import { type AnalyticsResult, apiGet, type NodeMetric } from "@/lib/api";
import { count, share } from "@/lib/format";

import ui from "../../../../ui.module.css";
import { ExecutionTable } from "./ExecutionTable";
import { ReworkTable } from "./ReworkTable";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Activity performance" };

const STATUSES = ["paired", "missing_start", "missing_complete", "ambiguous"] as const;

export default async function ActivityPerformancePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string; nodeId: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { id, nodeId } = await params;
  const query = await searchParams;
  const base = `/api/v1/analytics/${encodeURIComponent(id)}`;
  const [found, result] = await Promise.all([
    apiGet<NodeMetric>(`${base}/activities/${encodeURIComponent(nodeId)}`),
    apiGet<AnalyticsResult>(base),
  ]);
  if (found.kind === "not_found" || result.kind === "not_found") notFound();
  if (found.kind === "unreachable" || result.kind === "unreachable") {
    return <p className={ui.summary}>The activity cannot be shown while the API is unavailable</p>;
  }
  const metric = found.data;
  const edges = result.data.histogram_edges_us;
  const status = STATUSES.find((s) => s === query.status) ?? null;
  const node = encodeURIComponent(nodeId);
  const executions = `${base}/activities/${node}/executions${status ? `?status=${status}` : ""}`;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="activity-title">
        <div className={ui.sectionHead}>
          <h1 id="activity-title" className={ui.pageTitle}>
            <ActivityName activity={metric.activity} lifecycle={null} />
          </h1>
          <Link href={`/analytics/${id}`}>Back to the analytics</Link>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Executions</dt>
            <dd>{count(metric.executions)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(metric.cases)}</dd>
          </div>
          <div>
            <dt>Cases with rework</dt>
            <dd>
              {count(metric.rework_cases)} <span className={ui.meta}>({share(metric.rework_cases, metric.cases)})</span>
            </dd>
          </div>
          <div>
            <dt>Extra executions</dt>
            <dd>{count(metric.extra_executions)}</dd>
          </div>
        </dl>
        <p className={ui.meta}>An execution is an event without lifecycle, or a complete</p>
      </section>
      <section className={ui.section} aria-labelledby="processing-title">
        <div className={ui.sectionHead}>
          <h2 id="processing-title">Processing time</h2>
          <span className={ui.meta}>from a start to the complete paired with it</span>
        </div>
        <MetricPanel metric={metric.processing} unit="observations" edges={edges} label="Processing time" />
      </section>
      <section className={ui.section} aria-labelledby="waiting-title">
        <div className={ui.sectionHead}>
          <h2 id="waiting-title">Waiting time</h2>
          <span className={ui.meta}>from the case&apos;s latest earlier finished execution to the start</span>
        </div>
        <MetricPanel metric={metric.waiting} unit="paired executions" edges={edges} label="Waiting time" />
      </section>
      {metric.lifecycle_recorded ? <ExecutionTable path={executions} status={status} /> : null}
      <ReworkTable path={`${base}/activities/${node}/rework`} />
    </div>
  );
}
