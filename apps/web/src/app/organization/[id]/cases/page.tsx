import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CasesTable } from "@/components/organization/CasesTable";
import { ResultHead } from "@/components/organization/ResultHead";
import { readResource } from "@/components/organization/read";
import styles from "@/components/organization/organization.module.css";
import { PseudonymNotice } from "@/components/PseudonymNotice";
import { apiGet, type OrganizationResource, type OrganizationResult } from "@/lib/api";
import {
  type AddressQuery,
  analysisHref,
  casesHref,
  LEAST_NUMBERS,
  narrowSentence,
  NO_SUCH_RESOURCE,
  readCasesNarrow,
  RETURN_SENTENCE,
  stepsNotShown,
  summed,
  sumSentence,
  UNREADABLE,
  unordered,
} from "@/lib/organization";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases of an analysis" };

export default async function AnalysisCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable } = readCasesNarrow(await searchParams);
  const found = await apiGet<OrganizationResult>(`/api/v1/organization-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: analysisHref(result.id), backWords: "Back to the analysis" };
  const all = (
    <p>
      <Link href={casesHref(result.id)}>Show all cases</Link>
    </p>
  );
  if (unreadable.length > 0) {
    return (
      <ResultHead {...back} title="Cases">
        <div className={ui.notice} role="alert">
          <p>{UNREADABLE(unreadable)}</p>
        </div>
        {all}
      </ResultHead>
    );
  }
  const rows: OrganizationResource[] = [];
  const first = narrow.resource ?? narrow.returned_to ?? narrow.may_return_to;
  for (const number of [first, narrow.with]) {
    if (number === undefined) continue;
    const read = await readResource(result.id, number);
    if (read.kind !== "ok") {
      return (
        <ResultHead {...back} title="Cases">
          <p className={ui.summary}>
            {read.kind === "none" ? NO_SUCH_RESOURCE : "The cases cannot be shown while the API is unavailable"}
          </p>
          {all}
        </ResultHead>
      );
    }
    rows.push(read.row);
  }
  const [a, b] = rows;
  const extra = summed(narrow);
  const query = new URLSearchParams(narrow).toString();
  const narrowed = Object.keys(narrow).length > 0;
  return (
    <div className={ui.stack}>
      <ResultHead {...back} title="Cases">
        <p className={styles.answer}>{narrowSentence(narrow, a?.resource.label, b?.resource.label)}</p>
        {extra ? <p className={ui.body}>{sumSentence(result, extra)}</p> : null}
        {a && narrow.resource !== undefined && narrow.with === undefined ? (
          <p className={ui.body}>{stepsNotShown(a.resource.label, a.steps, a.cases)}</p>
        ) : null}
        {narrowed ? all : null}
      </ResultHead>
      <section className={ui.section} aria-labelledby="rows-title">
        <h2 id="rows-title" className={ui.visuallyHidden}>
          Case rows
        </h2>
        <p className={ui.body}>{RETURN_SENTENCE}</p>
        {unordered(result) ? <p className={ui.body}>{LEAST_NUMBERS}</p> : null}
        {rows.length > 0 ? <PseudonymNotice /> : null}
        <CasesTable key={query} id={result.id} datasetId={result.dataset_id} query={query} extra={extra} />
      </section>
    </div>
  );
}
