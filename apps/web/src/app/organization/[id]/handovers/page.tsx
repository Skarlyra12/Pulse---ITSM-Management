import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { HandoversTable } from "@/components/organization/HandoversTable";
import { ResultHead } from "@/components/organization/ResultHead";
import { readCase, readResource } from "@/components/organization/read";
import { apiGet, type OrganizationResult } from "@/lib/api";
import {
  type AddressQuery,
  analysisHref,
  HANDOVER_SENTENCE,
  LEAST_NUMBERS,
  NO_SUCH_CASE,
  NO_SUCH_RESOURCE,
  readHandoversNarrow,
  UNREADABLE,
  unordered,
} from "@/lib/organization";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Handovers" };

export default async function HandoversPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable } = readHandoversNarrow(await searchParams);
  const found = await apiGet<OrganizationResult>(`/api/v1/organization-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The handovers cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: analysisHref(result.id), backWords: "Back to the analysis" };
  if (unreadable.length > 0) {
    return (
      <ResultHead {...back} title="Handovers">
        <div className={ui.notice} role="alert">
          <p>{UNREADABLE(unreadable)}</p>
        </div>
      </ResultHead>
    );
  }
  const labels: Record<string, string> = {};
  for (const end of ["from", "to"] as const) {
    if (narrow[end] === undefined) continue;
    const read = await readResource(result.id, narrow[end]);
    if (read.kind !== "ok") {
      return (
        <ResultHead {...back} title="Handovers">
          <p className={ui.summary}>
            {read.kind === "none" ? NO_SUCH_RESOURCE : "The handovers cannot be shown while the API is unavailable"}
          </p>
        </ResultHead>
      );
    }
    labels[end] = read.row.resource.label;
  }
  // A case is named, and its list asked for, only when the result has its row.
  let caseId: string | undefined;
  if (narrow.case !== undefined) {
    const read = await readCase(result.id, narrow.case);
    if (read.kind !== "ok") {
      return (
        <ResultHead {...back} title="Handovers">
          <p className={ui.summary}>
            {read.kind === "none" ? NO_SUCH_CASE : "The handovers cannot be shown while the API is unavailable"}
          </p>
        </ResultHead>
      );
    }
    caseId = read.row.case_id;
  }
  const title =
    caseId !== undefined
      ? `Handovers of case ${caseId}`
      : `Handovers${labels.from !== undefined ? ` from ${labels.from}` : ""}${labels.to !== undefined ? ` to ${labels.to}` : ""}`;
  const query = new URLSearchParams(caseId !== undefined ? { case_id: caseId } : narrow).toString();
  return (
    <div className={ui.stack}>
      <ResultHead {...back} title={title} />
      <section className={ui.section} aria-labelledby="rows-title">
        <h2 id="rows-title" className={ui.visuallyHidden}>
          Handover rows
        </h2>
        <p className={ui.body}>{HANDOVER_SENTENCE}</p>
        {unordered(result) ? <p className={ui.body}>{LEAST_NUMBERS}</p> : null}
        <HandoversTable key={query} id={result.id} datasetId={result.dataset_id} query={query} />
      </section>
    </div>
  );
}
