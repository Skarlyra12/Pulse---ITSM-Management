/** Plain words for the reason codes of the analytics API (ADR-0028, ADR-0029). */

import { instant } from "@/lib/format";

const UNAVAILABLE: Record<string, string> = {
  no_completion_policy:
    "No end activities were declared, so no case is known to be complete. The observed span is measured instead",
  no_start_events:
    "The log records no start events for this activity, so when its executions began is unknown",
};

const EXCLUDED: Record<string, string> = {
  open: "open: the last event is not a finished end activity",
  missing_start: "missing start: the first event is not a declared start activity",
  undetermined: "undetermined: events tied at the first or last instant",
  single_event: "a single event: no span to measure",
  missing_complete: "a start never completed",
  ambiguous: "events that could not be paired without guessing",
  first_in_case: "nothing finished earlier in the case",
};

const STATUS: Record<string, string> = {
  complete: "Complete",
  open: "Open",
  missing_start: "Missing start",
  undetermined: "Undetermined",
  paired: "Paired",
  missing_complete: "Missing complete",
  ambiguous: "Ambiguous",
};

const AMBIGUITY: Record<string, string> = {
  overlapping_executions: "overlapping executions",
  resources_differ: "start and complete by different resources",
  suspended_or_resumed: "suspended or resumed",
  tied_last_events: "events tied at the last instant",
  tied_first_events: "events tied at the first instant",
  no_policy: "no completion policy",
};

export function unavailable(reason: string | null | undefined): string {
  return (reason && UNAVAILABLE[reason]) ?? "Not available for these events";
}

export function excluded(reason: string): string {
  return EXCLUDED[reason] ?? reason.replaceAll("_", " ");
}

export function statusLabel(status: string): string {
  return STATUS[status] ?? status;
}

export function reasonLabel(reason: string | null | undefined): string {
  return reason ? (AMBIGUITY[reason] ?? reason.replaceAll("_", " ")) : "";
}

/**
 * Where a waiting time starts: the earlier finished execution it was measured from (ADR-0029).
 * The activity and resource are named only when the API gives them, never inferred.
 */
export function waitingSource(previous: {
  activity?: string | null;
  timestamp: string;
  resource?: string | null;
}): string {
  const resource = previous.resource ? ` · ${previous.resource}` : "";
  const what = previous.activity ? `${previous.activity} completed` : "the previous completion at";
  return `from ${what} ${instant(previous.timestamp)}${resource}`;
}

/** The completion policy in a sentence. */
export function completionPolicy(config: Record<string, unknown>): string {
  const completion = (config.completion ?? {}) as { end_activities?: string[]; start_activities?: string[] };
  const ends = completion.end_activities ?? [];
  const starts = completion.start_activities ?? [];
  if (ends.length === 0) return "No completion policy: every case is undetermined";
  const list = (names: string[]) => names.join(", ");
  const start = starts.length ? `, and that begins with ${list(starts)}` : "";
  return `Complete: a case whose last event is a finished ${list(ends)}${start}`;
}

export function resourcePolicy(config: Record<string, unknown>): string {
  const lifecycle = (config.lifecycle ?? {}) as { resources?: string };
  return lifecycle.resources === "ignore"
    ? "Resources not consulted for pairing"
    : "Resources separate overlapping executions";
}
