import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActivitiesTable } from "@/components/conformance/ActivitiesTable";
import { ResultHead } from "@/components/conformance/ResultHead";
import { apiGet, type ConformanceResult } from "@/lib/api";
import { activitiesHref, type AddressQuery, readNarrow, resultHref } from "@/lib/conformance";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Activities" };

const TITLES: Record<string, string> = {
  "deviating=true": "Activities with a deviation",
  "deviating=false": "Activities without a deviation",
  "in_model=false": "Activities of the log that the model does not name",
  "in_model=true": "Activities that the model names",
  "in_log=false": "Activities of the model that the log never has",
  "in_log=true": "Activities that the log has",
};

export default async function ActivitiesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable } = readNarrow(await searchParams, ["deviating", "in_model", "in_log"]);
  const found = await apiGet<ConformanceResult>(`/api/v1/conformance-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The activities cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const query = new URLSearchParams(narrow).toString();
  const path = `/api/v1/conformance-results/${result.id}/activities${query ? `?${query}` : ""}`;
  const titles = Object.entries(narrow).map(([name, value]) => TITLES[`${name}=${value}`]!);
  return (
    <div className={ui.stack}>
      <ResultHead result={result} title="Activities" back={resultHref(result.id)} backWords="Back to the result">
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
          </div>
        ) : (
          <>
            {titles.map((title) => (
              <p key={title}>{title}</p>
            ))}
            <p className={ui.body}>Counted over the deviating cases whose deviations are listed.</p>
          </>
        )}
        {unreadable.length > 0 || titles.length > 0 ? (
          <p>
            <Link href={activitiesHref(result.id)}>Show all activities</Link>
          </p>
        ) : null}
      </ResultHead>
      {unreadable.length === 0 ? (
        <section className={ui.section} aria-labelledby="activity-rows">
          <h2 id="activity-rows" className={ui.visuallyHidden}>
            Activity rows
          </h2>
          <ActivitiesTable key={path} resultId={result.id} path={path} />
        </section>
      ) : null}
    </div>
  );
}
