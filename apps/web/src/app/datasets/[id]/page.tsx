import type { Metadata } from "next";
import { notFound } from "next/navigation";

import Link from "next/link";

import { projectionLabel } from "@/components/ActivityName";
import { ConformanceSection } from "@/components/conformance/ConformanceSection";
import { OrganizationSection } from "@/components/organization/OrganizationSection";
import { SlaSection } from "@/components/organization/SlaSection";
import { ScrollTable } from "@/components/ScrollTable";
import {
  apiGet,
  type ConformanceResultPage,
  type DatasetDetail,
  type OrganizationResultPage,
  type ProcessModelSummary,
  type ReferenceModelPage,
  type SlaResultPage,
  type SlaRulePage,
  type VariantGroupingPage,
} from "@/lib/api";
import { bytes, count, counted, instant, shortHash } from "@/lib/format";
import type { Query } from "@/lib/variants";

import ui from "../../ui.module.css";
import { DeleteDataset } from "./DeleteDataset";
import { EventsTable } from "./EventsTable";
import { RequestConformance } from "./RequestConformance";
import { RequestDiscovery } from "./RequestDiscovery";
import { RequestOrganization } from "./RequestOrganization";
import { RequestSla } from "./RequestSla";
import { RequestVariants } from "./RequestVariants";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Dataset" };

export default async function DatasetPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  // The case whose events are asked for; a repeated parameter cannot be read.
  const caseId = (await searchParams).case ?? "";
  const result = await apiGet<DatasetDetail>(`/api/v1/datasets/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The dataset cannot be shown while the API is unavailable</p>;
  }
  const dataset = result.data;
  const models = await apiGet<ProcessModelSummary[]>(
    `/api/v1/datasets/${encodeURIComponent(id)}/models`,
  );
  if (models.kind === "not_found") notFound(); // deleted since the first request
  const groupings = await apiGet<VariantGroupingPage>(
    `/api/v1/datasets/${encodeURIComponent(id)}/variants?limit=100`,
  );
  if (groupings.kind === "not_found") notFound();
  const checks = await apiGet<ConformanceResultPage>(
    `/api/v1/datasets/${encodeURIComponent(id)}/conformance?limit=100`,
  );
  if (checks.kind === "not_found") notFound();
  const references = await apiGet<ReferenceModelPage>("/api/v1/reference-models?limit=100");
  const analyses = await apiGet<OrganizationResultPage>(
    `/api/v1/datasets/${encodeURIComponent(id)}/organization?limit=100`,
  );
  if (analyses.kind === "not_found") notFound();
  const evaluations = await apiGet<SlaResultPage>(`/api/v1/datasets/${encodeURIComponent(id)}/sla?limit=100`);
  if (evaluations.kind === "not_found") notFound();
  const rules = await apiGet<SlaRulePage>("/api/v1/sla-rules?limit=100");
  // Anything but a list counts as not loaded, never as "none yet".
  const listed = <T extends { items: unknown[] }>(answer: { kind: string; data?: T }) =>
    answer.kind === "ok" && Array.isArray(answer.data?.items) ? answer.data : null;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="dataset-title">
        <div className={ui.sectionHead}>
          <h1 id="dataset-title" className={ui.pageTitle}>
            {dataset.name} <span className={ui.meta}>v{dataset.version}</span>
          </h1>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Events</dt>
            <dd>{count(dataset.event_count)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(dataset.case_count)}</dd>
          </div>
          <div>
            <dt>Activities</dt>
            <dd>{count(dataset.activity_count)}</dd>
          </div>
        </dl>
        <p className={ui.meta}>
          {instant(dataset.earliest_timestamp)} to {instant(dataset.latest_timestamp)}
        </p>
        <p className={ui.meta}>
          Imported {instant(dataset.published_at)} from {dataset.source.filename} (
          {dataset.source.format.toUpperCase()}, {bytes(dataset.source.bytes)}, sha256{" "}
          {shortHash(dataset.source.sha256)}) · {dataset.parser_version}
        </p>
      </section>

      <section className={ui.section} aria-labelledby="discovery">
        <div className={ui.sectionHead}>
          <h2 id="discovery">Process models</h2>
          <span className={ui.meta}>directly-follows graphs computed from these events</span>
        </div>
        {models.kind === "ok" && models.data.length > 0 ? (
          <ScrollTable label="Computed graphs">
            <table className={ui.table}>
              <thead>
                <tr>
                  <th scope="col">Nodes</th>
                  <th scope="col" className={ui.numeric}>
                    Activities
                  </th>
                  <th scope="col" className={ui.numeric}>
                    Transitions
                  </th>
                  <th scope="col">Algorithm</th>
                  <th scope="col">Computed</th>
                </tr>
              </thead>
              <tbody>
                {models.data.map((model) => (
                  <tr key={model.id}>
                    <th scope="row">
                      <Link href={`/models/${model.id}`}>{projectionLabel(model.config)}</Link>
                    </th>
                    <td className={ui.numeric}>{count(model.activities)}</td>
                    <td className={ui.numeric}>{count(model.transitions)}</td>
                    <td className={ui.mono}>
                      {model.algorithm} {model.algorithm_version}
                      {model.current ? "" : " (older version)"}
                    </td>
                    <td className={`${ui.mono} ${ui.nowrap}`}>{instant(model.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollTable>
        ) : models.kind === "ok" ? (
          <p className={ui.summary}>No process model yet</p>
        ) : (
          <p className={ui.summary}>Process models cannot be listed while the API is unavailable</p>
        )}
        <RequestDiscovery datasetId={dataset.id} />
      </section>

      <section className={ui.section} aria-labelledby="variants">
        <div className={ui.sectionHead}>
          <h2 id="variants">Variants</h2>
        </div>
        {groupings.kind !== "ok" ? (
          <p className={ui.summary}>Variants cannot be listed while the API is unavailable</p>
        ) : groupings.data.items.length === 0 ? (
          <p className={ui.summary}>No variants computed yet</p>
        ) : (
          <>
            <ScrollTable label="Computed variants">
              <table className={ui.table}>
                <thead>
                  <tr>
                    <th scope="col">Variants</th>
                    <th scope="col" className={ui.numeric}>
                      Cases
                    </th>
                    <th scope="col">Computed</th>
                  </tr>
                </thead>
                <tbody>
                  {groupings.data.items.map((grouping) => (
                    <tr key={grouping.id}>
                      <th scope="row">
                        <Link href={`/variants/${grouping.id}`}>{counted(grouping.variants, "variant")}</Link>
                        {grouping.current ? "" : " (older version)"}
                      </th>
                      <td className={ui.numeric}>
                        <Link href={`/variants/${grouping.id}/cases`}>{count(grouping.cases)}</Link>
                      </td>
                      <td className={ui.mono}>{instant(grouping.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </ScrollTable>
            {groupings.data.next_cursor ? <p className={ui.meta}>The newest 100 are listed</p> : null}
          </>
        )}
        <RequestVariants datasetId={dataset.id} />
      </section>

      <ConformanceSection results={listed<ConformanceResultPage>(checks)}>
        <RequestConformance datasetId={dataset.id} models={listed<ReferenceModelPage>(references)} />
      </ConformanceSection>

      <OrganizationSection results={listed<OrganizationResultPage>(analyses)}>
        <RequestOrganization datasetId={dataset.id} />
      </OrganizationSection>

      <SlaSection results={listed<SlaResultPage>(evaluations)}>
        <RequestSla datasetId={dataset.id} rules={listed<SlaRulePage>(rules)} />
      </SlaSection>

      {typeof caseId === "string" ? (
        <EventsTable key={caseId} datasetId={dataset.id} initialCase={caseId} />
      ) : (
        <p className={ui.notice} role="alert">
          This address cannot be read. Correct case
        </p>
      )}

      <section className={ui.section} aria-labelledby="danger-zone">
        <h2 id="danger-zone" className={ui.label}>
          Delete
        </h2>
        <DeleteDataset id={dataset.id} name={dataset.name} events={dataset.event_count} />
      </section>
    </div>
  );
}
