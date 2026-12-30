import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PairsTable } from "@/components/organization/PairsTable";
import { Parts } from "@/components/organization/Parts";
import { ResultHead } from "@/components/organization/ResultHead";
import { readResource } from "@/components/organization/read";
import styles from "@/components/organization/organization.module.css";
import { PseudonymNotice } from "@/components/PseudonymNotice";
import { apiGet, type OrganizationResult } from "@/lib/api";
import {
  analysisHref,
  isResourceNumber,
  LEAST_NUMBERS,
  NO_SUCH_RESOURCE,
  PAIRS_ORDER,
  COMMON_CASES_SENTENCE,
  resourceFacts,
  RETURN_SENTENCE,
  UNREADABLE,
  unordered,
  WORKLOAD_SENTENCE,
} from "@/lib/organization";

import ui from "../../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Resource" };

export default async function ResourcePage({ params }: { params: Promise<{ id: string; number: string }> }) {
  const { id, number } = await params;
  const found = await apiGet<OrganizationResult>(`/api/v1/organization-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The resource cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const back = { back: analysisHref(result.id), backWords: "Back to the analysis" };
  if (!isResourceNumber(number)) {
    return (
      <ResultHead {...back} title="Resource">
        <div className={ui.notice} role="alert">
          <p>{UNREADABLE(["resource"])}</p>
        </div>
      </ResultHead>
    );
  }
  const read = await readResource(result.id, number);
  if (read.kind !== "ok") {
    return (
      <ResultHead {...back} title="Resource">
        <p className={ui.summary}>
          {read.kind === "none" ? NO_SUCH_RESOURCE : "The resource cannot be shown while the API is unavailable"}
        </p>
      </ResultHead>
    );
  }
  const { row } = read;
  const path = `/api/v1/organization-results/${result.id}/pairs?resource=${row.resource.number}`;
  return (
    <div className={ui.stack}>
      <ResultHead {...back} title={row.resource.label}>
        <ul className={styles.lines}>
          {resourceFacts(result.id, result, row).map((parts, index) => (
            <li key={index}>
              <Parts parts={parts} />
            </li>
          ))}
        </ul>
      </ResultHead>
      <section className={ui.section} aria-labelledby="pairs-title" id="pairs">
        <h2 id="pairs-title">Resources with a common case</h2>
        <p className={ui.body}>{PAIRS_ORDER}</p>
        <PairsTable id={result.id} path={path} first={row.resource.number} above={<PseudonymNotice />} />
        <p className={ui.body}>{COMMON_CASES_SENTENCE}</p>
        <p className={ui.body}>{WORKLOAD_SENTENCE}</p>
        <p className={ui.body}>{RETURN_SENTENCE}</p>
        {unordered(result) ? <p className={ui.body}>{LEAST_NUMBERS}</p> : null}
      </section>
    </div>
  );
}
