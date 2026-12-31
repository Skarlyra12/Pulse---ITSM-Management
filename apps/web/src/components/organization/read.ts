/** Server reads that several pages of the analysis and of an evaluation share. */
import { notFound } from "next/navigation";

import {
  apiGet,
  type DatasetDetail,
  type OrganizationCase,
  type OrganizationCasePage,
  type OrganizationResource,
  type OrganizationResourcePage,
} from "@/lib/api";

/** The dataset's name and version, or "the dataset"; a deleted dataset is not found. */
export async function datasetName(datasetId: string): Promise<string> {
  const dataset = await apiGet<DatasetDetail>(`/api/v1/datasets/${datasetId}`);
  if (dataset.kind === "not_found") notFound();
  return dataset.kind === "ok" ? `${dataset.data.name} v${dataset.data.version}` : "the dataset";
}

export type ResourceRead =
  | { kind: "ok"; row: OrganizationResource }
  | { kind: "none" }
  | { kind: "unreachable" };

/** One resource's row by its number. A resource is named only when its row has loaded. */
export async function readResource(resultId: string, number: string): Promise<ResourceRead> {
  const found = await apiGet<OrganizationResourcePage>(
    `/api/v1/organization-results/${resultId}/resources?number=${number}`,
  );
  if (found.kind === "unreachable") return { kind: "unreachable" };
  if (found.kind === "not_found") notFound();
  const row = found.data.items[0];
  return row ? { kind: "ok", row } : { kind: "none" };
}

export type CaseRead = { kind: "ok"; row: OrganizationCase } | { kind: "none" } | { kind: "unreachable" };

/**
 * One case's row by its ID. A case is named only when its row has loaded. A case ID that the API
 * cannot read is one that the result does not have.
 */
export async function readCase(resultId: string, caseId: string): Promise<CaseRead> {
  const found = await apiGet<OrganizationCasePage>(
    `/api/v1/organization-results/${resultId}/cases?${new URLSearchParams({ case_id: caseId })}`,
  );
  if (found.kind === "unreachable") return { kind: "unreachable" };
  const row = found.kind === "ok" ? found.data.items[0] : undefined;
  return row ? { kind: "ok", row } : { kind: "none" };
}
