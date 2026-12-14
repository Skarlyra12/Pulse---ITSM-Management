/**
 * Server-side access to the Pulse API.
 *
 * Only server components call this module. The API URL is read from PULSE_API_URL at
 * request time, so the same image runs in any environment. The browser never learns it.
 */
import type { components } from "@pulse/contracts";

export type ReadinessReport = components["schemas"]["ReadinessReport"];
export type ComponentCheck = components["schemas"]["ComponentCheck"];

export type ReadinessResult =
  | { kind: "report"; report: ReadinessReport }
  | { kind: "unreachable" };

const REQUEST_TIMEOUT_MS = 5_000;

function apiUrl(): string {
  return process.env.PULSE_API_URL ?? "http://127.0.0.1:8000";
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

/** Fetch readiness. 200 and 503 both carry a report; anything else means unreachable. */
export async function getReadiness(): Promise<ReadinessResult> {
  // Sent to the API, which logs it with every line for this request, so web-side
  // errors below can be matched with the API's logs.
  const requestId = crypto.randomUUID().replaceAll("-", "");
  try {
    const response = await fetch(`${apiUrl()}/health/ready`, {
      cache: "no-store",
      headers: { accept: "application/json", "x-request-id": requestId },
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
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
    console.error("pulse-api readiness request failed", { requestId, error });
    return { kind: "unreachable" };
  }
}
