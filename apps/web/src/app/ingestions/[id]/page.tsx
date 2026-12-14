import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { apiGet, type IngestionJob } from "@/lib/api";

import ui from "../../ui.module.css";
import { JobProgress } from "./JobProgress";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Import" };

export default async function IngestionPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = await apiGet<IngestionJob>(`/api/v1/ingestions/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The import cannot be shown while the API is unavailable</p>;
  }
  return <JobProgress initial={result.data} />;
}
