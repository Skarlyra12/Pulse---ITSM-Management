import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { completionPolicy, resourcePolicy } from "@/components/analytics/text";
import { type Activity, type AnalyticsResultSummary, apiGet, type ProcessModel, type Schemas } from "@/lib/api";
import { count, instant, shortHash } from "@/lib/format";

import ui from "../../../ui.module.css";
import { RequestAnalytics } from "./RequestAnalytics";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Performance analytics" };

type ActivityPage = Schemas["ActivityPage"];

/** Every activity of a boundary list, following its cursor: at most 5,000 (ADR-0022). */
async function everyPage(path: string): Promise<{ kind: "ok"; data: ActivityPage } | { kind: "missing" }> {
  const items: Activity[] = [];
  let cursor: string | null = null;
  do {
    const page: Awaited<ReturnType<typeof apiGet<ActivityPage>>> = await apiGet<ActivityPage>(
      `${path}&limit=500${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`,
    );
    if (page.kind !== "ok") return { kind: "missing" };
    items.push(...page.data.items);
    cursor = page.data.next_cursor;
  } while (cursor);
  return { kind: "ok", data: { items, next_cursor: null } };
}

/** Activity names observed at a boundary, most frequent first, each with how often. */
function names(page: ActivityPage | null, field: "starts" | "ends"): { name: string; cases: number }[] {
  const seen = new Map<string, number>();
  for (const activity of page?.items ?? ([] as Activity[])) {
    seen.set(activity.activity, (seen.get(activity.activity) ?? 0) + activity[field]);
  }
  return [...seen].map(([name, cases]) => ({ name, cases })).sort((a, b) => b.cases - a.cases);
}

export default async function ModelAnalyticsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const base = `/api/v1/models/${encodeURIComponent(id)}`;
  const model = await apiGet<ProcessModel>(base);
  if (model.kind === "not_found") notFound();
  if (model.kind === "unreachable") {
    return <p className={ui.summary}>Analytics cannot be shown while the API is unavailable</p>;
  }
  const [results, ends, starts] = await Promise.all([
    apiGet<AnalyticsResultSummary[]>(`${base}/analytics`),
    everyPage(`${base}/activities?boundary=end`),
    everyPage(`${base}/activities?boundary=start`),
  ]);
  const listed = results.kind === "ok" ? results.data : [];
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="analytics-title">
        <div className={ui.sectionHead}>
          <h1 id="analytics-title" className={ui.pageTitle}>
            Performance analytics
          </h1>
          <span className={ui.actions}>
            <Link href={`/models/${id}`}>Model tables</Link>
            <Link href={`/models/${id}/explore`}>Process explorer</Link>
          </span>
        </div>
        <p className={ui.body}>
          Time between consecutive events of each case, case throughput, rework, and where the log
          records starts, processing and waiting time. Every figure can be followed back to the events
          behind it. Durations are observed: they show where cases spent time, not why.
        </p>
        <p className={ui.meta}>
          {count(model.data.events)} events in {count(model.data.cases)} cases · model checksum{" "}
          {shortHash(model.data.checksum)}
        </p>
      </section>

      <section className={ui.section} aria-labelledby="results-title">
        <div className={ui.sectionHead}>
          <h2 id="results-title">Results</h2>
        </div>
        {results.kind !== "ok" ? (
          <div className={ui.notice} role="alert">
            <p>The results could not be loaded while the API is unavailable</p>
          </div>
        ) : listed.length === 0 ? (
          <p className={ui.summary}>No analytics computed for this model yet</p>
        ) : (
          <div className={ui.tableWrap}>
            <table className={ui.table}>
              <thead>
                <tr>
                  <th scope="col">Computed</th>
                  <th scope="col">Completion policy</th>
                  <th scope="col">Lifecycle pairing</th>
                  <th scope="col">Engine</th>
                  <th scope="col">Checksum</th>
                </tr>
              </thead>
              <tbody>
                {listed.map((result) => (
                  <tr key={result.id}>
                    <th scope="row" className={ui.nowrap}>
                      <Link href={`/analytics/${result.id}`}>{instant(result.created_at)}</Link>
                    </th>
                    <td>{completionPolicy(result.config)}</td>
                    <td>{resourcePolicy(result.config)}</td>
                    <td className={`${ui.mono} ${ui.nowrap}`}>
                      {result.algorithm} {result.algorithm_version}
                    </td>
                    <td className={ui.mono}>{shortHash(result.checksum)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className={ui.section} aria-labelledby="request-title">
        <div className={ui.sectionHead}>
          <h2 id="request-title">Compute analytics</h2>
        </div>
        <RequestAnalytics
          modelId={id}
          ends={names(ends.kind === "ok" ? ends.data : null, "ends")}
          starts={names(starts.kind === "ok" ? starts.data : null, "starts")}
          endsFailed={ends.kind !== "ok"}
          startsFailed={starts.kind !== "ok"}
        />
      </section>
    </div>
  );
}
