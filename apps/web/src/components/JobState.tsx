import type {
  AnalyticsJob,
  ConformanceJob,
  DiscoveryJob,
  IngestionJob,
  OrganizationJob,
  VariantJob,
} from "@/lib/api";

import ui from "../app/ui.module.css";

const LABELS: Record<IngestionJob["status"], string> = {
  pending: "Waiting for a worker",
  validating: "Reading and validating",
  processing: "Loading events",
  completed: "Completed",
  failed: "Failed",
};

/** The job's real state, in words; the marker colour only repeats what the words say. */
export function JobState({ status }: { status: IngestionJob["status"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {LABELS[status]}
    </span>
  );
}

const DISCOVERY_LABELS: Record<DiscoveryJob["status"], string> = {
  pending: "Waiting for a worker",
  running: "Discovering",
  completed: "Completed",
  failed: "Failed",
};

export function DiscoveryState({ status }: { status: DiscoveryJob["status"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {DISCOVERY_LABELS[status]}
    </span>
  );
}

const ANALYTICS_LABELS: Record<AnalyticsJob["status"], string> = {
  pending: "Waiting for a worker",
  running: "Computing",
  completed: "Completed",
  failed: "Failed",
};

const VARIANT_RUNNING: Record<VariantJob["kind"], string> = {
  grouping: "Grouping cases",
  comparison: "Comparing",
  clustering: "Grouping similar variants",
};

export function VariantState({ status, kind }: { status: VariantJob["status"]; kind: VariantJob["kind"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  const label = status === "running" ? VARIANT_RUNNING[kind] : ANALYTICS_LABELS[status];
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {label}
    </span>
  );
}

const CONFORMANCE_LABELS: Record<ConformanceJob["status"], string> = {
  pending: "Waiting for a worker",
  running: "Checking",
  completed: "Completed",
  failed: "Failed",
};

export function ConformanceState({ status }: { status: ConformanceJob["status"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {CONFORMANCE_LABELS[status]}
    </span>
  );
}

/** A job of the organisational analysis or of an SLA evaluation. */
export function OrganizationState({ status, kind }: { status: OrganizationJob["status"]; kind: OrganizationJob["kind"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  const running = kind === "sla" ? "Evaluating" : "Analysing";
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {status === "running" ? running : ANALYTICS_LABELS[status]}
    </span>
  );
}

export function AnalyticsState({ status }: { status: AnalyticsJob["status"] }) {
  const tone = status === "completed" ? ui.pass : status === "failed" ? ui.fail : ui.active;
  return (
    <span className={tone} data-status={status}>
      <span className={ui.marker} aria-hidden="true" />
      {ANALYTICS_LABELS[status]}
    </span>
  );
}
