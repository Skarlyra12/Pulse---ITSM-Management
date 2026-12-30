import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CaseHandovers } from "@/components/organization/CaseHandovers";
import { Parts } from "@/components/organization/Parts";
import { ResultHead } from "@/components/organization/ResultHead";
import styles from "@/components/organization/organization.module.css";
import { PseudonymNotice } from "@/components/PseudonymNotice";
import {
  apiGet,
  type OrganizationCase,
  type OrganizationCasePage,
  type OrganizationResult,
} from "@/lib/api";
import {
  type AddressQuery,
  analysisHref,
  caseCounts,
  LEAST_NUMBERS,
  neighbouringSentence,
  NO_SUCH_CASE,
  otherEventsSentence,
  resourceHref,
  returnCell,
  RETURN_SENTENCE,
  UNREADABLE,
} from "@/lib/organization";
import { eventsHref } from "@/lib/variants";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Case of an analysis" };

/** "Returns to A and B", with the resources that the API sends first and the number beyond them. */
function To({ id, lead, list }: { id: string; lead: string; list: OrganizationCase["returned_to"] }) {
  if (list.count === 0) return null;
  const more = list.count - list.first_resources.length;
  return (
    <li>
      {lead}{" "}
      {list.first_resources.map((resource, index) => (
        <span key={resource.number}>
          {index > 0 ? ", " : ""}
          <Link href={resourceHref(id, resource.number)}>{resource.label}</Link>
        </span>
      ))}
      {more > 0 ? ` and ${more} more` : ""}
    </li>
  );
}

export default async function AnalysisCasePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const asked = (await searchParams).case;
  const found = await apiGet<OrganizationResult>(`/api/v1/organization-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The case cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: analysisHref(result.id), backWords: "Back to the analysis" };
  if (typeof asked !== "string" || asked === "") {
    return (
      <ResultHead {...back} title="Case">
        <div className={ui.notice} role="alert">
          <p>{UNREADABLE(["case"])}</p>
        </div>
      </ResultHead>
    );
  }
  const rows = await apiGet<OrganizationCasePage>(
    `/api/v1/organization-results/${result.id}/cases?${new URLSearchParams({ case_id: asked })}`,
  );
  const row = rows.kind === "ok" ? rows.data.items[0] : undefined;
  if (!row) {
    return (
      <ResultHead {...back} title="Case">
        <p className={ui.summary}>
          {rows.kind === "unreachable" ? "The case cannot be shown while the API is unavailable" : NO_SUCH_CASE}
        </p>
      </ResultHead>
    );
  }
  const events = eventsHref(result.dataset_id, row.case_id);
  const returns = row.returns === "returns" || row.returns === "order_not_recorded";
  return (
    <div className={ui.stack}>
      <ResultHead {...back} title={`Case ${row.case_id}`}>
        <p className={styles.answer}>
          <Link href={events}>{caseCounts(row)}</Link>
        </p>
        {row.other_events > 0 ? (
          <p className={styles.answer}>
            <Link href={events}>{otherEventsSentence(row.other_events)}</Link>
          </p>
        ) : null}
        <p className={ui.body}>
          <Parts parts={neighbouringSentence(result.id, row, events)} />
        </p>
        <p>
          <Link href={events}>Events of this case</Link>
        </p>
      </ResultHead>
      <section className={ui.section} aria-labelledby="returns-title">
        <h2 id="returns-title">Return</h2>
        <p className={styles.answer}>{returnCell(row.returns)}</p>
        {row.returned_to.count > 0 || row.may_return_to.count > 0 ? <PseudonymNotice /> : null}
        <ul className={styles.lines}>
          <To id={result.id} lead="Returns to" list={row.returned_to} />
          <To id={result.id} lead="May return to" list={row.may_return_to} />
        </ul>
        {returns || row.may_return_to.count > 0 ? <p className={ui.body}>{RETURN_SENTENCE}</p> : null}
      </section>
      <section className={ui.section} aria-labelledby="handovers-title">
        <h2 id="handovers-title">Handovers</h2>
        {row.order_not_recorded > 0 ? <p className={ui.body}>{LEAST_NUMBERS}</p> : null}
        <PseudonymNotice />
        <CaseHandovers id={result.id} caseId={row.case_id} />
      </section>
    </div>
  );
}
