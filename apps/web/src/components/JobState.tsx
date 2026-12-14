import type { IngestionJob } from "@/lib/api";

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
