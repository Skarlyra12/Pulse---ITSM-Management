import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CasesTable } from "@/components/conformance/CasesTable";
import { ResultHead } from "@/components/conformance/ResultHead";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ConformanceResult } from "@/lib/api";
import { type AddressQuery, casesHref, readNarrow, resultHref, undescribed } from "@/lib/conformance";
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

/** The cases that the narrowing by verdict names, or all of them. */
function subject(narrow: Record<string, string>): string {
  const { verdict, reason, limit_scope: scope, may_be_incomplete: mark, not_listed: left } = narrow;
  if (left) {
    const why = left === "form" ? "one explanation" : "all explanations";
    return `Deviating cases whose deviations are not listed: limit for ${why}`;
  }
  if (mark !== undefined) return `Deviating cases that ${mark === "true" ? "may be incomplete" : "cannot be completed"}`;
  if (reason === "order") return "Undetermined cases: order not recorded";
  if (reason === "limit" || scope) {
    const which = scope ? `, limit for ${scope === "form" ? "one form" : "all checks"}` : "";
    return `Undetermined cases: not checked${which}`;
  }
  if (verdict === "without_steps") return "Cases without a completed activity";
  if (verdict) return `${verdict[0]!.toUpperCase()}${verdict.slice(1)} cases`;
  return "Cases";
}

/** The narrowing in one sentence: verdict, then form, then activity. */
function sentence(narrow: Record<string, string>): string {
  let said = subject(narrow);
  if (narrow.form) said += ` of form ${count(Number(narrow.form))}`;
  if (narrow.activity && narrow.kind) {
    said += ` with ${narrow.kind === "extra" ? "an extra" : "a missing"} ${narrow.activity}`;
  }
  if (narrow.with_other_events === "true") said += " with events that are not completed activities";
  if (narrow.with_other_events === "false") said += " whose events are all completed activities";
  return said === "Cases" ? "All cases" : said;
}

export default async function ConformanceCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable: unread } = readNarrow(await searchParams, NAMES);
  // Values that can each be read may still name a list that no sentence describes.
  const unreadable = unread.length > 0 ? unread : undescribed(narrow);
  const found = await apiGet<ConformanceResult>(`/api/v1/conformance-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const query = new URLSearchParams(narrow).toString();
  const path = `/api/v1/conformance-results/${result.id}/cases${query ? `?${query}` : ""}`;
  const narrowed = Object.keys(narrow).length > 0;
  // An activity is named only above a list that has loaded: the table says the sentence then.
  const named = narrow.activity !== undefined;
  return (
    <div className={ui.stack}>
      <ResultHead result={result} title="Cases" back={resultHref(result.id)} backWords="Back to the result">
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
          </div>
        ) : named ? null : (
          <p className={styles.answer}>{sentence(narrow)}</p>
        )}
        {unreadable.length > 0 || narrowed ? (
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
          <CasesTable key={path} resultId={result.id} path={path} title={named ? sentence(narrow) : undefined} />
        </section>
      ) : null}
    </div>
  );
}
