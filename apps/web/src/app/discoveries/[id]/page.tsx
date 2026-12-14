import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { apiGet, type DiscoveryJob } from "@/lib/api";

import ui from "../../ui.module.css";
import { DiscoveryProgress } from "./DiscoveryProgress";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Discovery" };

export default async function DiscoveryPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = await apiGet<DiscoveryJob>(`/api/v1/discoveries/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The discovery cannot be shown while the API is unavailable</p>;
  }
  return <DiscoveryProgress initial={result.data} />;
}
