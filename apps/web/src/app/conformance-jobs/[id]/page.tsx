import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { ConformanceProgress } from "@/components/conformance/ConformanceProgress";
import { apiGet, type ConformanceJob } from "@/lib/api";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Conformance check" };

export default async function ConformanceJobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await apiGet<ConformanceJob>(`/api/v1/conformance-jobs/${encodeURIComponent(id)}`);
  if (job.kind === "not_found") notFound();
  if (job.kind === "unreachable") {
    return <p className={ui.summary}>The job cannot be shown while the API is unavailable</p>;
  }
  return <ConformanceProgress initial={job.data} />;
}
