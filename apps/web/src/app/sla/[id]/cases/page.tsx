import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ResultHead } from "@/components/organization/ResultHead";
import { SlaCasesTable } from "@/components/organization/SlaCasesTable";
import styles from "@/components/organization/organization.module.css";
import { apiGet, type SlaResult, type SlaRule } from "@/lib/api";
import {
  type AddressQuery,
  readSlaNarrow,
  slaCasesHref,
  slaHref,
  slaNarrowSentence,
  UNREADABLE,
  verdictSentence,
  WHAT_A_VERDICT_SAYS,
  HOW_TIME_IS_COUNTED,
} from "@/lib/organization";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Cases of an evaluation" };

export default async function EvaluationCasesPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const { narrow, unreadable } = readSlaNarrow(await searchParams);
  const found = await apiGet<SlaResult>(`/api/v1/sla-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: slaHref(result.id), backWords: "Back to the evaluation" };
  const all = (
    <p>
      <Link href={slaCasesHref(result.id)}>Show all cases</Link>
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
  const rule = await apiGet<SlaRule>(`/api/v1/sla-rules/${result.rule.id}`);
  if (rule.kind !== "ok") {
    return <p className={ui.summary}>The cases cannot be shown while the API is unavailable</p>;
  }
  const activities = { start: rule.data.rule.start.activity, end: rule.data.rule.end.activity };
  const query = new URLSearchParams(narrow).toString();
  const { verdict, detail } = narrow;
  // A verdict that is narrowed to one kind is explained above its cases.
  const explained =
    verdict && (detail || !["breached", "undetermined", "not_applicable"].includes(verdict))
      ? verdictSentence(verdict as Parameters<typeof verdictSentence>[0], (detail ?? null) as never, activities)
      : null;
  return (
    <div className={ui.stack}>
      <ResultHead {...back} title="Cases">
        <p className={styles.answer}>{slaNarrowSentence(narrow)}</p>
        {explained ? <p className={ui.body}>{explained}</p> : null}
        <p className={ui.body}>{WHAT_A_VERDICT_SAYS}</p>
        <p className={ui.body}>{HOW_TIME_IS_COUNTED}</p>
        {query ? all : null}
      </ResultHead>
      <section className={ui.section} aria-labelledby="rows-title">
        <h2 id="rows-title" className={ui.visuallyHidden}>
          Case rows
        </h2>
        <SlaCasesTable
          key={query}
          id={result.id}
          datasetId={result.dataset_id}
          query={query}
          within={result.within_seconds}
          activities={activities}
        />
      </section>
    </div>
  );
}
