import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { VariantProgress } from "@/components/variants/VariantProgress";
import { apiGet, type VariantJob } from "@/lib/api";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Variant job" };

export default async function VariantJobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await apiGet<VariantJob>(`/api/v1/variant-jobs/${encodeURIComponent(id)}`);
  if (job.kind === "not_found") notFound();
  if (job.kind === "unreachable") {
    return <p className={ui.summary}>The job cannot be shown while the API is unavailable</p>;
  }
  return <VariantProgress initial={job.data} />;
}
