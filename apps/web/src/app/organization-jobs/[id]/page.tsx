import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { OrganizationProgress } from "@/components/organization/OrganizationProgress";
import { apiGet, type OrganizationJob } from "@/lib/api";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Job" };

export default async function OrganizationJobPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await apiGet<OrganizationJob>(`/api/v1/organization-jobs/${encodeURIComponent(id)}`);
  if (job.kind === "not_found") notFound();
  if (job.kind === "unreachable") {
    return <p className={ui.summary}>The job cannot be shown while the API is unavailable</p>;
  }
  return <OrganizationProgress initial={job.data} />;
}
