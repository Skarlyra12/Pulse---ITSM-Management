import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActivityName } from "@/components/ActivityName";
import { MetricPanel } from "@/components/analytics/MetricPanel";
import { type AnalyticsResult, apiGet, type TransitionMetric } from "@/lib/api";

import ui from "../../../../ui.module.css";
import { PairTable } from "./PairTable";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Transition timing" };

export default async function TransitionTimingPage({ params }: { params: Promise<{ id: string; edgeId: string }> }) {
  const { id, edgeId } = await params;
  const base = `/api/v1/analytics/${encodeURIComponent(id)}`;
  const [found, result] = await Promise.all([
    apiGet<TransitionMetric>(`${base}/transitions/${encodeURIComponent(edgeId)}`),
    apiGet<AnalyticsResult>(base),
  ]);
  if (found.kind === "not_found" || result.kind === "not_found") notFound();
  if (found.kind === "unreachable" || result.kind === "unreachable") {
    return <p className={ui.summary}>The transition cannot be shown while the API is unavailable</p>;
  }
  const transition = found.data;
  const metric = {
    available: true,
    reason: null,
    considered: transition.elapsed.count,
    eligible: transition.elapsed.count,
    excluded: {},
    distribution: transition.elapsed,
  };
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="transition-title">
        <div className={ui.sectionHead}>
          <h1 id="transition-title" className={ui.pageTitle}>
            <ActivityName activity={transition.source.activity} lifecycle={transition.source.lifecycle} />
            {" → "}
            <ActivityName activity={transition.target.activity} lifecycle={transition.target.lifecycle} />
          </h1>
          <Link href={`/analytics/${id}`}>Back to the analytics</Link>
        </div>
        <p className={ui.body}>
          Time from each event of the first activity to the next event of the same case. It is the
          time between two observations, not the time either activity took, and not a cause.
        </p>
        <MetricPanel metric={metric} unit="pairs" edges={result.data.histogram_edges_us} label="Time between the events" />
      </section>
      <PairTable path={`${base}/transitions/${encodeURIComponent(edgeId)}/pairs`} />
    </div>
  );
}
