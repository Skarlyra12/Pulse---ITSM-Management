/**
 * Server-side access to the Pulse API.
 *
 * Server components call `apiGet`. The API URL is read from PULSE_API_URL at request
 * time, so one image runs in every environment, and the browser never learns it. Browser
 * code goes through the same-origin proxy under /api/v1 instead (see `client.ts`), as
 * `getPresentation` does.
 */
import type { components } from "@pulse/contracts";

import { callApi } from "@/lib/client";

export type Schemas = components["schemas"];
export type Presentation = Schemas["Presentation"];
export type ReadinessReport = Schemas["ReadinessReport"];
export type ComponentCheck = Schemas["ComponentCheck"];
export type DatasetSummary = Schemas["DatasetSummary"];
export type DatasetDetail = Schemas["DatasetDetail"];
export type IngestionJob = Schemas["IngestionJobView"];
export type QualityReport = Schemas["QualityReport"];
export type DiscoveryJob = Schemas["DiscoveryJobView"];
export type ProcessModel = Schemas["ProcessModelView"];
export type ProcessModelSummary = Schemas["ProcessModelSummary"];
export type Activity = Schemas["ActivityView"];
export type Transition = Schemas["TransitionView"];
export type AnalyticsJob = Schemas["AnalyticsJobView"];
export type AnalyticsResult = Schemas["AnalyticsResultView"];
export type AnalyticsResultSummary = Schemas["AnalyticsResultSummary"];
export type MetricView = Schemas["MetricView"];
export type Distribution = Schemas["DistributionView"];
export type TransitionMetric = Schemas["TransitionMetricView"];
export type ActivityMetric = Schemas["ActivityMetricView"];
export type ActivityMetricItem = Schemas["ActivityMetricItem"];
export type NodeMetric = Schemas["NodeMetricView"];
export type Bottlenecks = Schemas["BottleneckPage"];
export type Overlay = Schemas["OverlayView"];
export type CaseContribution = Schemas["CaseContributionView"];
export type Execution = Schemas["ExecutionView"];
export type ReworkCase = Schemas["ReworkCaseView"];
export type ElapsedPair = Schemas["ElapsedPairView"];
export type VariantJob = Schemas["VariantJob"];
export type VariantGrouping = Schemas["VariantGrouping"];
export type VariantGroupingPage = Schemas["VariantGroupingPage"];
export type VariantActivity = Schemas["VariantActivity"];
export type VariantActivityPage = Schemas["VariantActivityPage"];
export type VariantRankingPage = Schemas["VariantRankingPage"];
export type RankedVariant = Schemas["RankedVariant"];
export type Variant = Schemas["Variant"];
export type VariantStep = Schemas["VariantStep"];
export type VariantCase = Schemas["VariantCase"];
export type CaseFilterInput = Schemas["CaseFilterInput"];
export type CaseFilterView = Schemas["CaseFilterView"];
export type VariantComparison = Schemas["VariantComparison"];
export type VariantComparisonSummary = Schemas["VariantComparisonSummary"];
export type VariantComparisonItem = Schemas["VariantComparisonItem"];
export type VariantRef = Schemas["VariantRef"];
export type VariantClustering = Schemas["VariantClustering"];
export type VariantClusteringPage = Schemas["VariantClusteringPage"];
export type VariantCluster = Schemas["VariantCluster"];
export type VariantClusterPage = Schemas["VariantClusterPage"];
export type VariantClusterMember = Schemas["VariantClusterMember"];
export type VariantDifference = Schemas["VariantDifference"];
export type VariantChange = Schemas["VariantChange"];
export type ReferenceModel = Schemas["ReferenceModel"];
export type ReferenceModelSummary = Schemas["ReferenceModelSummary"];
export type ReferenceModelPage = Schemas["ReferenceModelPage"];
export type ReferenceModelProblem = Schemas["ReferenceModelProblem"];
export type ModelBlock = Schemas["Block"];
export type ConformanceJob = Schemas["ConformanceJob"];
export type ConformanceResult = Schemas["ConformanceResult"];
export type ConformanceResultSummary = Schemas["ConformanceResultSummary"];
export type ConformanceResultPage = Schemas["ConformanceResultPage"];
export type ConformanceBudgetUse = Schemas["ConformanceBudgetUse"];
export type ConformanceForm = Schemas["ConformanceForm"];
export type FormStep = Schemas["FormStep"];
export type AlignmentMove = Schemas["AlignmentMove"];
export type ConformanceActivity = Schemas["ConformanceActivity"];
export type ConformanceCase = Schemas["ConformanceCase"];
export type Deviation = Schemas["Deviation"];
export type OrganizationJob = Schemas["OrganizationJob"];
export type OrganizationResult = Schemas["OrganizationResult"];
export type OrganizationResultSummary = Schemas["OrganizationResultSummary"];
export type OrganizationResultPage = Schemas["OrganizationResultPage"];
export type OrganizationResource = Schemas["OrganizationResource"];
export type OrganizationResourcePage = Schemas["OrganizationResourcePage"];
export type OrganizationPair = Schemas["OrganizationPair"];
export type OrganizationPairPage = Schemas["OrganizationPairPage"];
export type OrganizationCase = Schemas["OrganizationCase"];
export type OrganizationCasePage = Schemas["OrganizationCasePage"];
export type Handover = Schemas["Handover"];
export type HandoverPage = Schemas["HandoverPage"];
export type ResourceRef = Schemas["ResourceRef"];
export type SlaRule = Schemas["SlaRule"];
export type SlaRuleSummary = Schemas["SlaRuleSummary"];
export type SlaRulePage = Schemas["SlaRulePage"];
export type SlaRuleProblem = Schemas["SlaRuleProblem"];
export type SlaResult = Schemas["SlaResult"];
export type SlaResultSummary = Schemas["SlaResultSummary"];
export type SlaResultPage = Schemas["SlaResultPage"];
export type SlaCase = Schemas["SlaCase"];
export type SlaCasePage = Schemas["SlaCasePage"];

export type ApiResult<T> =
  | { kind: "ok"; data: T }
  | { kind: "not_found" }
  | { kind: "unreachable" };

export type ReadinessResult = { kind: "report"; report: ReadinessReport } | { kind: "unreachable" };

const REQUEST_TIMEOUT_MS = 5_000;

export function apiUrl(): string {
  return process.env.PULSE_API_URL ?? "http://127.0.0.1:8000";
}

export function newRequestId(): string {
  return crypto.randomUUID().replaceAll("-", "");
}

async function request(path: string): Promise<{ response: Response; requestId: string }> {
  const requestId = newRequestId();
  const response = await fetch(`${apiUrl()}${path}`, {
    cache: "no-store",
    headers: { accept: "application/json", "x-request-id": requestId },
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  return { response, requestId };
}

/**
 * GET a JSON resource. 404 is a normal outcome; anything unexpected is "unreachable". A log line
 * holds the path without its query, which can hold a case ID.
 */
export async function apiGet<T>(path: string): Promise<ApiResult<T>> {
  const [logged] = path.split("?", 1);
  try {
    const { response, requestId } = await request(path);
    // 422: the identifier in the path is malformed, so the resource cannot exist.
    if (response.status === 404 || response.status === 422) return { kind: "not_found" };
    if (!response.ok) {
      console.error(`pulse-api GET ${logged} returned HTTP ${response.status}`, { requestId });
      return { kind: "unreachable" };
    }
    return { kind: "ok", data: (await response.json()) as T };
  } catch (error) {
    console.error(`pulse-api GET ${logged} failed`, { error });
    return { kind: "unreachable" };
  }
}

function isReadinessReport(value: unknown): value is ReadinessReport {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    (candidate.status === "ready" || candidate.status === "not_ready") &&
    typeof candidate.version === "string" &&
    Array.isArray(candidate.checks)
  );
}

/** Called by browser code: how this deployment shows resources (ADR-0048). */
export function getPresentation(): Promise<Presentation> {
  return callApi<Presentation>("/api/v1/presentation");
}

/** Readiness: 200 and 503 both carry a report; anything else means unreachable. */
export async function getReadiness(): Promise<ReadinessResult> {
  try {
    const { response, requestId } = await request("/health/ready");
    if (response.status !== 200 && response.status !== 503) {
      console.error(`pulse-api readiness returned HTTP ${response.status}`, { requestId });
      return { kind: "unreachable" };
    }
    const body: unknown = await response.json();
    if (!isReadinessReport(body)) {
      console.error("pulse-api readiness response did not match the contract", { requestId });
      return { kind: "unreachable" };
    }
    return { kind: "report", report: body };
  } catch (error) {
    console.error("pulse-api readiness request failed", { error });
    return { kind: "unreachable" };
  }
}
