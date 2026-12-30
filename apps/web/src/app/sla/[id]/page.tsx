import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Parts } from "@/components/organization/Parts";
import { ResultHead } from "@/components/organization/ResultHead";
import { datasetName } from "@/components/organization/read";
import styles from "@/components/organization/organization.module.css";
import { apiGet, type SlaResult, type SlaRule } from "@/lib/api";
import { count, instant, shortHash } from "@/lib/format";
import {
  changedParts,
  complianceParts,
  EARLIER_VERSION,
  HOW_TIME_IS_COUNTED,
  ruleHref,
  ruleSentences,
  slaCasesHref,
  verdictParts,
  VERDICTS,
  WHAT_A_VERDICT_SAYS,
} from "@/lib/organization";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "SLA evaluation" };

/** How many cases have each verdict and detail, as the result counts them. */
function counts(result: SlaResult): number[] {
  return [
    result.met,
    result.breached_by.end_recorded,
    result.breached_by.end_not_recorded,
    result.open,
    result.undetermined_order,
    result.undetermined_attribute,
    result.not_applicable.other_value,
    result.not_applicable.attribute_not_recorded,
    result.no_start,
  ];
}

export default async function EvaluationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await apiGet<SlaResult>(`/api/v1/sla-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The evaluation cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const name = await datasetName(result.dataset_id);
  // A rule with a result cannot be deleted, so anything but the rule is an API that is away.
  const rule = await apiGet<SlaRule>(`/api/v1/sla-rules/${result.rule.id}`);
  if (rule.kind !== "ok") {
    return <p className={ui.summary}>The evaluation cannot be shown while the API is unavailable</p>;
  }
  const numbers = counts(result);
  return (
    <div className={ui.stack}>
      <ResultHead
        back={`/datasets/${result.dataset_id}`}
        backWords="Back to the dataset"
        title={
          <>
            <Link href={`/datasets/${result.dataset_id}`}>{name}</Link> evaluated against{" "}
            <Link href={ruleHref(result.rule.id)}>{result.rule.name}</Link>
          </>
        }
        meta={
          <>
            {result.algorithm} {result.algorithm_version} · checksum {shortHash(result.checksum)} · evaluated{" "}
            {instant(result.created_at)}
            {result.current ? "" : ` · ${EARLIER_VERSION}`}
          </>
        }
      >
        <div className={styles.answer}>
          {ruleSentences(rule.data).map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
      </ResultHead>

      <section className={ui.section} aria-labelledby="verdicts-title">
        <h2 id="verdicts-title">Verdicts</h2>
        <p className={styles.answer}>
          <Parts parts={verdictParts(result.id, result, rule.data.rule.start.activity)} />
        </p>
        {changedParts(result.id, result).map((parts, index) => (
          <p key={index} className={styles.answer}>
            <Parts parts={parts} />
          </p>
        ))}
      </section>

      <section className={ui.section} aria-labelledby="compliance-title">
        <h2 id="compliance-title">Compliance</h2>
        {complianceParts(result.id, result).map((parts, index) => (
          <p key={index} className={styles.answer}>
            <Parts parts={parts} />
          </p>
        ))}
        <p className={ui.body}>{WHAT_A_VERDICT_SAYS}</p>
        <p className={ui.body}>{HOW_TIME_IS_COUNTED}</p>
      </section>

      <section className={ui.section} aria-labelledby="cases-title">
        <h2 id="cases-title">Cases by verdict</h2>
        <ul className={styles.lines}>
          {VERDICTS.map((entry, index) => (
            <li key={entry.label}>
              <Link href={slaCasesHref(result.id, entry.detail ? { verdict: entry.verdict, detail: entry.detail } : { verdict: entry.verdict })}>
                {entry.label}: {count(numbers[index]!)}
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
