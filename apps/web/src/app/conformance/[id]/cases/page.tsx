import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CasesTable } from "@/components/conformance/CasesTable";
import { ResultHead } from "@/components/conformance/ResultHead";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ConformanceResult } from "@/lib/api";
import { type AddressQuery, casesHref, readNarrow, resultHref } from "@/lib/conformance";
import { count } from "@/lib/format";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases of a result" };

const NAMES = [
  "verdict",
  "reason",
  "limit_scope",
  "may_be_incomplete",
  "not_listed",
  "with_other_events",
  "form",
  "activity",
  "kind",
] as const;

/** The narrowing as sentences: the links that led here. */
function sentences(narrow: Record<string, string>): string[] {
  const { verdict, reason, limit_scope: scope, may_be_incomplete: mark, not_listed: left } = narrow;
  const said: string[] = [];
  if (mark !== undefined) {
    said.push(`Deviating cases that ${mark === "true" ? "may be incomplete" : "cannot be completed"}`);
  } else if (reason === "order") said.push("Undetermined cases: order not recorded");
  else if (reason === "limit") said.push("Undetermined cases: not checked");
  else if (verdict === "without_steps") said.push("Cases without a completed activity");
  else if (verdict) said.push(`${verdict[0]!.toUpperCase()}${verdict.slice(1)} cases`);
  if (scope) said.push(`Left out by the limit for ${scope === "form" ? "one form" : "all checks of this result"}`);
  if (left) {
    said.push(
      "Deviating cases whose deviations are not listed: limit for " +
        (left === "form" ? "one explanation" : "all explanations of this result"),
    );
  }
  if (narrow.with_other_events !== undefined) {
    said.push(
      narrow.with_other_events === "true"
        ? "Cases with events that are not steps"
        : "Cases whose events are all steps",
    );
  }
  if (narrow.form) said.push(`Cases of form ${count(Number(narrow.form))}`);
  if (narrow.activity && narrow.kind) {
    said.push(`Cases with ${narrow.kind === "extra" ? "an extra" : "a missing"} ${narrow.activity}`);
  }
  return said;
}

export default async function ConformanceCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable } = readNarrow(await searchParams, NAMES);
  const found = await apiGet<ConformanceResult>(`/api/v1/conformance-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const query = new URLSearchParams(narrow).toString();
  const path = `/api/v1/conformance-results/${result.id}/cases${query ? `?${query}` : ""}`;
  const titles = sentences(narrow);
  return (
    <div className={ui.stack}>
      <ResultHead result={result} title="Cases" back={resultHref(result.id)} backWords="Back to the result">
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
          </div>
        ) : (
          <ul className={styles.lines} role="list" aria-label="Which cases">
            {titles.length === 0 ? <li>All cases</li> : null}
            {titles.map((title) => (
              <li key={title}>{title}</li>
            ))}
          </ul>
        )}
        {unreadable.length > 0 || titles.length > 0 ? (
          <p>
            <Link href={casesHref(result.id)}>Show all cases</Link>
          </p>
        ) : null}
      </ResultHead>
      {unreadable.length === 0 ? (
        <section className={ui.section} aria-labelledby="case-rows">
          <h2 id="case-rows" className={ui.visuallyHidden}>
            Case rows
          </h2>
          <CasesTable key={path} resultId={result.id} path={path} />
        </section>
      ) : null}
    </div>
  );
}
