import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Matrix } from "@/components/organization/Matrix";
import { PairsTable } from "@/components/organization/PairsTable";
import { Parts } from "@/components/organization/Parts";
import { ResourcesTable } from "@/components/organization/ResourcesTable";
import { ResultHead } from "@/components/organization/ResultHead";
import { datasetName } from "@/components/organization/read";
import styles from "@/components/organization/organization.module.css";
import { apiGet, type OrganizationResult } from "@/lib/api";
import { instant, shortHash } from "@/lib/format";
import {
  type AddressQuery,
  analysisHref,
  COMMON_CASES_SENTENCE,
  countedParts,
  EARLIER_VERSION,
  HANDOVER_SENTENCE,
  LEAST_NUMBERS,
  MATRIX_LIMIT,
  matrixRefusal,
  neighbouringParts,
  NO_RESOURCES,
  PAIRS_ORDER,
  RESOURCES_ORDER,
  RETURN_SENTENCE,
  returnsParts,
  UNREADABLE,
  unordered,
  WORKLOAD_SENTENCE,
} from "@/lib/organization";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Resources" };

export default async function AnalysisPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<AddressQuery>;
}) {
  const { id } = await params;
  const asked = (await searchParams).handovers;
  const found = await apiGet<OrganizationResult>(`/api/v1/organization-results/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The analysis cannot be shown while the API is unavailable</p>;
  }
  const result = found.data;
  const name = await datasetName(result.dataset_id);
  const least = unordered(result) ? <p className={ui.body}>{LEAST_NUMBERS}</p> : null;
  const narrowed = asked === "true";
  const unreadable = asked !== undefined && !narrowed;
  const pairsPath = `/api/v1/organization-results/${result.id}/pairs${narrowed ? "?handovers=true" : ""}`;
  return (
    <div className={ui.stack}>
      <ResultHead
        back={`/datasets/${result.dataset_id}`}
        backWords="Back to the dataset"
        title={
          <>
            Resources of <Link href={`/datasets/${result.dataset_id}`}>{name}</Link>
          </>
        }
        meta={
          <>
            {result.algorithm} {result.algorithm_version} · checksum {shortHash(result.checksum)} · computed{" "}
            {instant(result.created_at)}
            {result.current ? "" : ` · ${EARLIER_VERSION}`}
          </>
        }
      />

      <section className={ui.section} aria-labelledby="counted-title">
        <h2 id="counted-title">What was counted</h2>
        <p className={styles.answer}>
          <Parts parts={countedParts(result.id, result)} />
        </p>
      </section>

      <section className={ui.section} aria-labelledby="neighbouring-title">
        <h2 id="neighbouring-title">Neighbouring steps</h2>
        <p className={styles.answer}>
          <Parts parts={neighbouringParts(result.id, result)} />
        </p>
        <p className={ui.body}>{HANDOVER_SENTENCE}</p>
      </section>

      <section className={ui.section} aria-labelledby="returns-title">
        <h2 id="returns-title">Returns</h2>
        <p className={styles.answer}>
          <Parts parts={returnsParts(result.id, result)} />
        </p>
        <p className={ui.body}>{RETURN_SENTENCE}</p>
      </section>

      {result.resources === 0 ? (
        <section className={ui.section}>
          <p className={ui.summary}>{NO_RESOURCES}</p>
        </section>
      ) : (
        <>
          <section className={ui.section} aria-labelledby="resources-title">
            <h2 id="resources-title">Resources</h2>
            <p className={ui.body}>{RESOURCES_ORDER}</p>
            <ResourcesTable id={result.id} attributed={result.attributed_steps} />
            <p className={ui.body}>{WORKLOAD_SENTENCE}</p>
            {least}
          </section>

          <section className={ui.section} aria-labelledby="pairs-title">
            <h2 id="pairs-title">Handovers and common cases</h2>
            {result.resources <= MATRIX_LIMIT ? (
              <>
                <Matrix id={result.id} />
                <p className={ui.body}>{WORKLOAD_SENTENCE}</p>
              </>
            ) : (
              <p className={ui.body}>{matrixRefusal(result.resources)}</p>
            )}
            <p className={ui.body}>{PAIRS_ORDER}</p>
            {unreadable ? (
              <div className={ui.notice} role="alert">
                <p>{UNREADABLE(["handovers"])}</p>
              </div>
            ) : (
              <>
                <p>
                  {narrowed ? (
                    <Link href={analysisHref(result.id)}>All pairs</Link>
                  ) : (
                    <Link href={analysisHref(result.id, { handovers: true })}>Only pairs with a handover</Link>
                  )}
                </p>
                <PairsTable key={pairsPath} id={result.id} path={pairsPath} />
              </>
            )}
            <p className={ui.body}>{COMMON_CASES_SENTENCE}</p>
            <p className={ui.body}>{WORKLOAD_SENTENCE}</p>
            {least}
          </section>
        </>
      )}
    </div>
  );
}
