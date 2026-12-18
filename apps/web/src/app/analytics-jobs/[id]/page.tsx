import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { type AnalyticsJob, apiGet } from "@/lib/api";

import ui from "../../ui.module.css";
import { AnalyticsProgress } from "./AnalyticsProgress";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Analytics job" };

export default async function AnalyticsJobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await apiGet<AnalyticsJob>(`/api/v1/analytics-jobs/${encodeURIComponent(id)}`);
  if (job.kind === "not_found") notFound();
  if (job.kind === "unreachable") {
    return <p className={ui.summary}>The job cannot be shown while the API is unavailable</p>;
  }
  return <AnalyticsProgress initial={job.data} />;
}
