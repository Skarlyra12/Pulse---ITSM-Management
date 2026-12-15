import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import styles from "@/components/analytics/analytics.module.css";
import { completionPolicy } from "@/components/analytics/text";
import { type AnalyticsResult, apiGet } from "@/lib/api";

import ui from "../../../ui.module.css";
import { CaseTable } from "./CaseTable";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases behind the analytics" };

const STATUSES = ["complete", "open", "missing_start", "undetermined"] as const;

export default async function CasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { id } = await params;
  const query = await searchParams;
  const found = await apiGet<AnalyticsResult>(`/api/v1/analytics/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  // Read the filter as the API would; anything else falls back to no filter.
  const status = STATUSES.find((s) => s === query.status) ?? null;
  const rework = query.rework === "true";
  const order = query.order === "longest" ? "longest" : "case";
  const api = new URLSearchParams({ order });
  if (status) api.set("status", status);
  if (rework) api.set("rework", "true");
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="cases-title">
        <div className={ui.sectionHead}>
          <h1 id="cases-title" className={ui.pageTitle}>
            Cases
          </h1>
          <Link href={`/analytics/${id}`}>Back to the analytics</Link>
        </div>
        <p className={styles.policy}>{completionPolicy(found.data.config)}.</p>
        <form method="get" className={styles.filters} aria-label="Filter the cases">
          <div className={ui.field}>
            <label className={ui.label} htmlFor="status">
              Status
            </label>
            <select id="status" name="status" className={ui.select} defaultValue={status ?? ""}>
              <option value="">Any</option>
              <option value="complete">Complete</option>
              <option value="open">Open</option>
              <option value="missing_start">Missing start</option>
              <option value="undetermined">Undetermined</option>
            </select>
          </div>
          <div className={ui.field}>
            <label className={ui.label} htmlFor="order">
              Order
            </label>
            <select id="order" name="order" className={ui.select} defaultValue={order}>
              <option value="case">By case ID</option>
              <option value="longest">Longest span first</option>
            </select>
          </div>
          <label className={ui.label}>
            <input type="checkbox" name="rework" value="true" defaultChecked={rework} /> Only cases with rework
          </label>
          <button type="submit" className={ui.button}>
            Apply
          </button>
        </form>
      </section>
      <CaseTable path={`/api/v1/analytics/${id}/cases?${api}`} />
    </div>
  );
}
