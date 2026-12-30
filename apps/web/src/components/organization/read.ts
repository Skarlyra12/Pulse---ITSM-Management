/** Server reads that several pages of the analysis and of an evaluation share. */
import { notFound } from "next/navigation";

import { apiGet, type DatasetDetail, type OrganizationResource, type OrganizationResourcePage } from "@/lib/api";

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
