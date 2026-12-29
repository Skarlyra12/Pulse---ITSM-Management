import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { CaseDeviations } from "@/components/conformance/CaseDeviations";
import { firstInstants, FormLine } from "@/components/conformance/FormLine";
import { ResultHead } from "@/components/conformance/ResultHead";
import { WhatAVerdictSays } from "@/components/conformance/VerdictSummary";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ConformanceCase, type ConformanceResult, type Schemas } from "@/lib/api";
import {
  type AddressQuery,
  casesHref,
  formHref,
  notListedSentence,
  STEPS_AT_ONE_INSTANT,
  verdictLabel,
  verdictSentences,
} from "@/lib/conformance";
import { count } from "@/lib/format";
import { eventsHref } from "@/lib/variants";

import ui from "../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Case" };

export default async function ConformanceCasePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const caseId = (await searchParams).case;
  const base = `/api/v1/conformance-results/${encodeURIComponent(id)}`;
  const found = await apiGet<ConformanceResult>(base);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The case cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: casesHref(result.id), backWords: "Back to the cases" };
  if (typeof caseId !== "string" || caseId === "") {
    return (
      <ResultHead result={result} title="Case" {...back}>
        <div className={ui.notice} role="alert">
          <p>This address cannot be read. Correct case</p>
        </div>
      </ResultHead>
    );
  }
  const narrow = new URLSearchParams({ case_id: caseId });
  const listed = await apiGet<Schemas["ConformanceCasePage"]>(`${base}/cases?${narrow}`);
  if (listed.kind === "unreachable") {
    return <p className={ui.summary}>The case cannot be shown while the API is unavailable</p>;
  }
  const row: ConformanceCase | undefined = listed.kind === "ok" ? listed.data.items[0] : undefined;
  if (!row) {
    return (
      <ResultHead result={result} title="Case" {...back}>
        <p className={ui.summary}>This result has no such case</p>
      </ResultHead>
    );
  }
  const form = row.form;
  const shared = form?.instants.some((size) => size > 1) ?? false;
  // This page shows every step that the list of cases carries.
  const groups = form ? firstInstants(form.first_steps, form.instants, form.first_steps.length) : [];
  const shown = groups.reduce((sum, group) => sum + group.length, 0);
  return (
    <div className={ui.stack}>
      <ResultHead result={result} title={`Case ${row.case_id}`} {...back}>
        <div className={styles.answer}>
          <p>{verdictLabel(row)}</p>
          {verdictSentences(row, result.budgets.check).map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
        {row.verdict === null ? null : <WhatAVerdictSays />}
        {row.other_events > 0 ? (
          <p className={`${ui.body} ${styles.figures}`}>
            {count(row.other_events)} of its events{" "}
            {row.other_events === 1
              ? "is not a completed activity and is not part of the check."
              : "are not completed activities and are not part of the check."}
          </p>
        ) : null}
        <p>
          <Link href={eventsHref(result.dataset_id, row.case_id)}>Events of this case</Link>
        </p>
      </ResultHead>

      {form ? (
        <section className={ui.section} aria-labelledby="form-title">
          <div className={ui.sectionHead}>
            <h2 id="form-title">
              Form <Link href={formHref(result.id, form.number)}>{count(form.number)}</Link>
            </h2>
          </div>
          {shared ? <p className={ui.meta}>{STEPS_AT_ONE_INSTANT}</p> : null}
          <FormLine
            label={`Steps of case ${row.case_id}`}
            groups={groups}
            hidden={form.step_count - shown}
            moreHref={formHref(result.id, form.number)}
          />
        </section>
      ) : null}

      {row.verdict === "deviating" ? (
        <section className={ui.section} aria-labelledby="deviations-title">
          <div className={ui.sectionHead}>
            <h2 id="deviations-title">Deviations</h2>
          </div>
          {row.not_listed !== null ? (
            <p className={styles.figures}>{notListedSentence(row.not_listed, result.budgets.alignment)}</p>
          ) : (
            <CaseDeviations path={`${base}/deviations?${narrow}`} shared={shared} />
          )}
        </section>
      ) : null}
    </div>
  );
}
