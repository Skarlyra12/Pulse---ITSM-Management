/**
 * The words, addresses, narrowings and requests of the organisational analysis and of SLA
 * rules (ADR-0047 to ADR-0049). The sentences are those of the interface specification of
 * Phase 07, section 3; the pages render them as they stand here.
 */

import type {
  OrganizationCase,
  OrganizationResult,
  OrganizationResultSummary,
  SlaCase,
  SlaResult,
  SlaResultSummary,
  SlaRule,
  SlaRuleProblem,
} from "./api";
import { count, counted, duration, exactDuration, instant } from "./format";
import { variantShare } from "./variants";

// --- sentences with links ------------------------------------------------------------------

/** A figure or a name in a sentence that opens something. */
export type Linked = { text: string; href: string };
export type Part = string | Linked;

export const link = (text: string | number, href: string): Linked => ({
  text: typeof text === "number" ? count(text) : text,
  href,
});

/** The words as a reader meets them, without the addresses. */
export const textOf = (parts: Part[]): string =>
  parts.map((part) => (typeof part === "string" ? part : part.text)).join("");

const many = (n: number, one: string, more: string) => (n === 1 ? one : more);

// --- addresses -----------------------------------------------------------------------------

type Narrow = Record<string, string | number | boolean>;

function withNarrow(path: string, narrow: Narrow): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(narrow)) params.set(name, String(value));
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

export const analysisHref = (id: string, narrow: Narrow = {}) => withNarrow(`/organization/${id}`, narrow);
export const resourceHref = (id: string, number: number) => `/organization/${id}/resources/${number}`;
export const handoversHref = (id: string, narrow: Narrow) => withNarrow(`/organization/${id}/handovers`, narrow);
export const casesHref = (id: string, narrow: Narrow = {}) => withNarrow(`/organization/${id}/cases`, narrow);
export const caseHref = (id: string, caseId: string) => withNarrow(`/organization/${id}/case`, { case: caseId });
export const organizationJobHref = (id: string) => `/organization-jobs/${id}`;
export const rulesHref = "/sla-rules";
export const ruleHref = (id: string) => `/sla-rules/${id}`;
export const slaHref = (id: string) => `/sla/${id}`;
export const slaCasesHref = (id: string, narrow: Narrow = {}) => withNarrow(`/sla/${id}/cases`, narrow);

// --- what an address says ------------------------------------------------------------------

export type AddressQuery = Record<string, string | string[] | undefined>;

const NUMBER = /^[1-9]\d{0,8}$/;
export const isResourceNumber = (value: string) => NUMBER.test(value);

const CASE_VALUES: Record<string, (value: string) => boolean> = {
  returns: (v) => ["returns", "order_not_recorded", "none", "no_resource", "without_steps"].includes(v),
  resource: isResourceNumber,
  with: isResourceNumber,
  returned_to: isResourceNumber,
  may_return_to: isResourceNumber,
  pair_class: (v) =>
    ["handover", "same_resource", "resource_not_recorded", "order_not_recorded"].includes(v),
  unattributed_step: (v) => v === "true",
  other_events: (v) => v === "true",
};

const CASE_CONTROLS: Record<string, string> = {
  returns: "return class",
  resource: "resource",
  with: "second resource",
  returned_to: "returned to",
  may_return_to: "may return to",
  pair_class: "class of pairs",
  unattributed_step: "steps without a resource",
  other_events: "other events",
};

function readValues(
  query: AddressQuery,
  values: Record<string, (value: string) => boolean>,
  controls: Record<string, string>,
) {
  const narrow: Record<string, string> = {};
  const unreadable: string[] = [];
  for (const [name, readable] of Object.entries(values)) {
    const value = query[name];
    if (value === undefined) continue;
    if (typeof value === "string" && readable(value)) narrow[name] = value;
    else unreadable.push(controls[name] ?? name);
  }
  return { narrow, unreadable };
}

/** The cases list takes one narrowing, or a resource with a second one. */
export function readCasesNarrow(query: AddressQuery) {
  const { narrow, unreadable } = readValues(query, CASE_VALUES, CASE_CONTROLS);
  if (unreadable.length === 0) {
    const names = Object.keys(narrow);
    const pair = names.length === 2 && narrow.resource !== undefined && narrow.with !== undefined;
    if ((names.length > 1 && !pair) || (names.length === 1 && narrow.with !== undefined)) {
      unreadable.push(...names.map((name) => CASE_CONTROLS[name]!));
    }
  }
  return { narrow, unreadable };
}

/** The handovers list takes a case, a pair of resources, or one end of a pair. */
export function readHandoversNarrow(query: AddressQuery) {
  const values = {
    from: isResourceNumber,
    to: isResourceNumber,
    case: (v: string) => v !== "",
  };
  const { narrow, unreadable } = readValues(query, values, {});
  if (unreadable.length === 0) {
    const names = Object.keys(narrow);
    if (names.length === 0) unreadable.push("from", "to or case");
    else if (narrow.case !== undefined && names.length > 1) unreadable.push(...names);
  }
  return { narrow, unreadable };
}

export const UNREADABLE = (controls: string[]) => `This address cannot be read. Correct ${controls.join(" and ")}`;

// --- states --------------------------------------------------------------------------------

export const NOT_RECORDED = "not recorded";
export const NO_SUCH_RESOURCE = "This result has no such resource";
export const NO_SUCH_CASE = "This result has no such case";
export const NO_RESOURCES =
  "No completed activity of this dataset names a resource, so there is nothing to count between resources";
export const DEMO = "This demo shows prepared results only";
export const EARLIER_VERSION = "from an earlier version of this code";

// --- the analysis --------------------------------------------------------------------------

/** "What was counted": every figure of it opens cases, but the sum of all events. */
export function countedParts(id: string, result: OrganizationResult): Part[] {
  const all = casesHref(id);
  const unattributed = result.steps - result.attributed_steps;
  const unattributedHref = casesHref(id, { unattributed_step: true });
  const parts: Part[] = [
    "Of ",
    link(counted(result.cases, "case"), all),
    `, ${count(result.cases_with_steps)} ${many(result.cases_with_steps, "has", "have")} a completed activity and `,
    link(result.cases_without_steps, casesHref(id, { returns: "without_steps" })),
    ` ${many(result.cases_without_steps, "has", "have")} none. `,
  ];
  const others = result.events - result.steps;
  const resourceSentence = (): Part[] => [
    link(result.attributed_steps, all),
    ` ${many(result.attributed_steps, "names", "name")} a resource and `,
    link(unattributed, unattributedHref),
    ` ${many(unattributed, "does", "do")} not, in `,
    link(counted(result.cases_with_unattributed_step, "case"), unattributedHref),
    ".",
  ];
  if (others === 0) {
    parts.push(
      "All ",
      link(result.steps, all),
      ` ${many(result.steps, "event is a completed activity", "events are completed activities")}; `,
      ...resourceSentence(),
    );
    return parts;
  }
  const otherHref = casesHref(id, { other_events: true });
  parts.push(
    `Of ${counted(result.events, "event")}, `,
    link(result.steps, all),
    ` ${many(result.steps, "is a completed activity", "are completed activities")}. `,
    link(others, otherHref),
    ` ${many(others, "is", "are")} not (`,
  );
  result.other_events.forEach((other, index) => {
    parts.push(`${index ? ", " : ""}${other.lifecycle}: `, link(other.events, otherHref));
  });
  parts.push(
    "), in ",
    link(counted(result.cases_with_other_events, "case"), otherHref),
    "; they and their resources take no part. ",
    `Of the ${count(result.steps)}, `,
    ...resourceSentence(),
  );
  return parts;
}

/** "Neighbouring steps", with the two bounds when some order is not recorded. */
export function neighbouringParts(id: string, result: OrganizationResult): Part[] {
  const { pairs, handovers, same_resource: same, resource_not_recorded: unknown } = result.neighbouring;
  const order = result.neighbouring.order_not_recorded;
  const of = (name: string) => casesHref(id, { pair_class: name });
  const cases = (name: string, n: number) => link(counted(n, "case"), of(name));
  const parts: Part[] = [
    `Between neighbouring steps of a case there ${many(pairs, "is", "are")} ${counted(pairs, "pair")}. `,
    link(handovers.pairs, of("handover")),
    ` ${many(handovers.pairs, "is a handover", "are handovers")}, in `,
    cases("handover", handovers.cases),
    ": the two steps name different resources. ",
    link(same.pairs, of("same_resource")),
    ` ${many(same.pairs, "stays", "stay")} with the same resource, in `,
    cases("same_resource", same.cases),
    ". In ",
    link(unknown.pairs, of("resource_not_recorded")),
    " a resource is not recorded, in ",
    cases("resource_not_recorded", unknown.cases),
    ". In ",
    link(order.pairs, of("order_not_recorded")),
    " the order of the steps is not recorded.",
  ];
  if (order.pairs > 0) {
    parts.push(
      " Steps recorded at the same instant have no recorded order, so ",
      link(counted(order.pairs, "pair"), of("order_not_recorded")),
      ", in ",
      cases("order_not_recorded", order.cases),
      `, cannot be read. The log holds at least ${count(result.neighbouring.at_least)} and at most ` +
        `${counted(result.neighbouring.at_most, "handover")}. These are bounds: the number lies between them ` +
        "and need not reach either.",
    );
  }
  return parts;
}

export const HANDOVER_SENTENCE =
  "A handover is two neighbouring steps of a case that different resources recorded. It shows what the log " +
  "recorded, not that work was passed from one to the other. Steps of work done in parallel alternate in the " +
  "same way.";

export const LEAST_NUMBERS =
  "The order of some steps is not recorded. Each number of handovers here is the least that the log supports; " +
  "it can be higher.";

export const unordered = (result: { neighbouring: { order_not_recorded: { pairs: number } } }) =>
  result.neighbouring.order_not_recorded.pairs > 0;

export const RETURN_SENTENCE =
  "A case returns to a resource when it has a step by it, a later step by another resource, and a later step " +
  "by the first again. A return is a recorded sequence of steps. By itself it is neither rework nor " +
  "inefficiency: nothing records that the case left the resource in between, and two resources that work on a " +
  "case at the same time look the same.";

/**
 * The first paragraph on returns. The cases with a step that names a resource are the sum of
 * the three classes: the one number that the page adds up itself.
 */
export function returnsParts(id: string, result: OrganizationResult): Part[] {
  const { returning, order_not_recorded: order, none, no_resource: nameless } = result.returns;
  const attributed = returning + order + none;
  const of = (name: string) => casesHref(id, { returns: name });
  const parts: Part[] = [
    `Of the ${counted(attributed, "case")} with a step that names a resource, `,
    link(returning, of("returns")),
    ` ${many(returning, "returns", "return")} to a resource, `,
    link(order, of("order_not_recorded")),
    " may return (the order of their steps is not recorded) and ",
    link(none, of("none")),
    ` ${many(none, "does", "do")} not.`,
  ];
  if (nameless > 0) {
    parts.push(
      " ",
      link(nameless, of("no_resource")),
      ` more ${many(nameless, "case has", "cases have")} completed activities and ` +
        `${many(nameless, "none names", "none names")} a resource.`,
    );
  }
  return parts;
}

export const WORKLOAD_SENTENCE =
  "These are counts of recorded steps and cases. They are not a measure of productivity, utilisation or " +
  "individual performance, nor of effort, time spent or the quality of work. A resource can be a person, a " +
  "team or a system.";

export const RESOURCES_ORDER =
  "The rows are in the order of their number of steps. The order says nothing else about a resource.";
export const PAIRS_ORDER =
  "The rows are in the order of their number of handovers. The order says nothing else about a pair.";
export const COMMON_CASES_SENTENCE =
  "Cases with both counts the cases in which each resource has a step. It does not say that they worked at " +
  "the same time or with each other.";

export const stepShare = (steps: number, whole: number) =>
  `${count(steps)} of ${count(whole)} (${variantShare(steps, whole)})`;

export const MATRIX_LIMIT = 12;
export const matrixRefusal = (resources: number) =>
  `The matrix is shown for at most ${MATRIX_LIMIT} resources. This result has ${count(resources)}; ` +
  "the list below is complete.";

/** One resource: its steps and cases, and what it gives, receives and shares. */
export function resourceFacts(
  id: string,
  result: OrganizationResult,
  row: {
    resource: { number: number };
    steps: number;
    cases: number;
    handovers_out: number;
    handovers_in: number;
    partners: number;
    cases_returned_to: number;
    cases_may_return_to: number;
  },
): Part[][] {
  const n = row.resource.number;
  const cases = casesHref(id, { resource: n });
  return [
    [
      link(counted(row.steps, "step"), cases),
      ` (${variantShare(row.steps, result.attributed_steps)} of the `,
      link(result.attributed_steps, casesHref(id)),
      ` steps that name a resource) in `,
      link(counted(row.cases, "case"), cases),
    ],
    [
      "gives ",
      link(counted(row.handovers_out, "handover"), handoversHref(id, { from: n })),
      " and receives ",
      link(row.handovers_in, handoversHref(id, { to: n })),
    ],
    ["shares a case with ", link(counted(row.partners, "resource"), "#pairs")],
    [
      link(counted(row.cases_returned_to, "case"), casesHref(id, { returned_to: n })),
      ` ${many(row.cases_returned_to, "returns", "return")} to it`,
    ],
    [
      link(row.cases_may_return_to, casesHref(id, { may_return_to: n })),
      " may return to it: the order is not recorded",
    ],
  ];
}

// --- the cases of an analysis --------------------------------------------------------------

/** The class of pairs or events whose own count the list adds up, or null. */
export type Summed = "handover" | "same_resource" | "resource_not_recorded" | "order_not_recorded" | "unattributed_step" | "other_events";

export function summed(narrow: Record<string, string>): Summed | null {
  if (narrow.pair_class) return narrow.pair_class as Summed;
  if (narrow.unattributed_step) return "unattributed_step";
  return narrow.other_events ? "other_events" : null;
}

export const SUMMED_COLUMN: Record<Summed, string> = {
  handover: "Handover pairs",
  same_resource: "Same-resource pairs",
  resource_not_recorded: "Pairs with a resource not recorded",
  order_not_recorded: "Pairs with no recorded order",
  unattributed_step: "Steps with no resource",
  other_events: "Events not completed activities",
};

/** The figure of the list's last column in one row. */
export function rowFigure(row: OrganizationCase, what: Summed): number {
  if (what === "handover") return row.handovers;
  if (what === "unattributed_step") return row.steps - row.attributed_steps;
  return row[what];
}

/** "The 171 pairs are the sum of the last column over these 79 cases." */
export function sumSentence(result: OrganizationResult, what: Summed): string {
  const n = result.neighbouring;
  const [figure, cases, noun] =
    what === "unattributed_step"
      ? [result.steps - result.attributed_steps, result.cases_with_unattributed_step, "step"]
      : what === "other_events"
        ? [result.events - result.steps, result.cases_with_other_events, "event"]
        : [n[what === "handover" ? "handovers" : what].pairs, n[what === "handover" ? "handovers" : what].cases, "pair"];
  return (
    `The ${counted(figure, noun)} ${many(figure, "is", "are")} the sum of the last column over ` +
    `${many(cases, "this", "these")} ${counted(cases, "case")}.`
  );
}

/** The narrowing as a sentence; `a` and `b` are the labels of the rows that have loaded. */
export function narrowSentence(narrow: Record<string, string>, a = "", b = ""): string {
  const returns: Record<string, string> = {
    returns: "Cases that return to a resource",
    order_not_recorded: "Cases that may return to a resource: order not recorded",
    none: "Cases that do not return to a resource",
    no_resource: "Cases whose steps name no resource",
    without_steps: "Cases without a completed activity",
  };
  const pairs: Record<string, string> = {
    handover: "Cases with a handover",
    same_resource: "Cases with neighbouring steps of the same resource",
    resource_not_recorded: "Cases with neighbouring steps of which one names no resource",
    order_not_recorded: "Cases with neighbouring steps whose order is not recorded",
  };
  if (narrow.returns) return returns[narrow.returns]!;
  if (narrow.pair_class) return pairs[narrow.pair_class]!;
  if (narrow.unattributed_step) return "Cases with a step that names no resource";
  if (narrow.other_events) return "Cases with events that are not completed activities";
  if (narrow.with) return `Cases with steps by ${a} and by ${b}`;
  if (narrow.resource) return `Cases with a step by ${a}`;
  if (narrow.returned_to) return `Cases that return to ${a}`;
  if (narrow.may_return_to) return `Cases that may return to ${a}: order not recorded`;
  return "All cases";
}

export const stepsNotShown = (label: string, steps: number, cases: number) =>
  `${label} has ${counted(steps, "step")} in ${many(cases, "this", "these")} ${counted(cases, "case")}. ` +
  `This list does not show how many of a case's steps are ${label}'s; the events of a case show them.`;

export const RETURN_CELLS: Record<string, string> = {
  returns: "Returns",
  order_not_recorded: "May return: order not recorded",
  none: "Does not return",
  no_resource: "No resource recorded",
};
export const returnCell = (value: OrganizationCase["returns"]) => (value ? RETURN_CELLS[value]! : "Not assessed");

/** "5 completed activities, 2 of them name a resource; 2 resources" */
export function caseCounts(row: OrganizationCase): string {
  return (
    `${counted(row.steps, "completed activity", "completed activities")}, ${count(row.attributed_steps)} of them ` +
    `${many(row.attributed_steps, "names", "name")} a resource; ${counted(row.resources, "resource")}`
  );
}

export const otherEventsSentence = (events: number) =>
  `${count(events)} of its events ` +
  many(events, "is not a completed activity and takes no part", "are not completed activities and take no part");

export function neighbouringSentence(id: string, row: OrganizationCase, events: string): Part[] {
  const pairs = row.handovers + row.same_resource + row.resource_not_recorded + row.order_not_recorded;
  return [
    `Of its ${counted(pairs, "neighbouring pair")}, `,
    link(row.handovers, handoversHref(id, { case: row.case_id })),
    ` ${many(row.handovers, "is a handover", "are handovers")}, `,
    link(row.same_resource, events),
    ` ${many(row.same_resource, "stays", "stay")} with the same resource, `,
    link(row.resource_not_recorded, events),
    ` ${many(row.resource_not_recorded, "has", "have")} a resource that is not recorded and `,
    link(row.order_not_recorded, events),
    ` ${many(row.order_not_recorded, "has", "have")} no recorded order.`,
  ];
}

export const handoverLine = (h: { from: { label: string }; to: { label: string }; from_record: number; to_record: number }) =>
  `record ${h.from_record}, ${h.from.label}, to record ${h.to_record}, ${h.to.label}`;

// --- the dataset page ----------------------------------------------------------------------

export function analysisLine(summary: OrganizationResultSummary): string {
  const unknown = summary.order_not_recorded;
  const handovers = `${unknown > 0 ? "at least " : ""}${counted(summary.handovers, "handover")}`;
  const tail =
    unknown > 0
      ? `; the order of ${counted(unknown, "neighbouring pair")} is not recorded`
      : "";
  return (
    `${counted(summary.resources, "resource")}, ${handovers} in ${counted(summary.cases_with_steps, "case")} ` +
    `with a completed activity${tail}`
  );
}

export function evaluationLine(summary: SlaResultSummary): string {
  const unknown = summary.undetermined_attribute;
  const tail =
    unknown > 0 ? `; for ${count(unknown)} more it is not recorded whether the rule applies` : "";
  return (
    `${count(summary.met)} met, ${count(summary.breached)} breached ` +
    `(${count(summary.breached_end_not_recorded)} without a recorded end), ${count(summary.open)} open, ` +
    `${count(summary.undetermined_order)} undetermined for an order, of ${counted(summary.applicable, "case")} ` +
    `the rule applies to${tail}`
  );
}

// --- rules ---------------------------------------------------------------------------------

export const RULE_HELP =
  "A rule is a JSON document in Pulse's format. It names the cases it applies to, the activity that starts " +
  "the clock, the activity that stops it, and the limit in seconds.";

export const limitWords = (seconds: number) =>
  `${duration(seconds * 1_000_000)} (${counted(seconds, "second")})`;

/** A rule in three sentences. */
export function ruleSentences(rule: Pick<SlaRule, "rule" | "within_seconds">): string[] {
  const { applies_to: conditions, start, end } = rule.rule;
  const said = conditions.map((condition) => {
    const values =
      condition.values.length === 1 ? condition.values[0]! : `one of ${condition.values.join(", ")}`;
    return `${condition.attribute} as ${values}`;
  });
  const applies =
    conditions.length === 0
      ? "Applies to every case."
      : `Applies to cases whose first ${start.activity} records ${said.join(" and ")}.`;
  return [
    applies,
    `The clock starts at the first completed ${start.activity} and stops at the first completed ` +
      `${end.activity} after it.`,
    `The limit is ${limitWords(rule.within_seconds)}, counted around the clock.`,
  ];
}

export const ruleUses = (results: number) =>
  `${counted(results, "evaluation")} ${many(results, "uses", "use")} it`;

export function ruleInUse(rule: Pick<SlaRule, "results" | "live_jobs">): string[] {
  const words: string[] = [];
  if (rule.results > 0) {
    words.push(
      `This rule has ${counted(rule.results, "evaluation")}. An evaluation leaves only with its dataset, ` +
        "so the rule cannot be deleted before them.",
    );
  }
  if (rule.live_jobs > 0 || words.length === 0) {
    words.push("An evaluation with this rule is waiting or running, so the rule cannot be deleted yet.");
  }
  return words;
}

type Refusal = Partial<Omit<SlaRuleProblem, "rule">> & { rule?: string };

/** Why a document was refused: the rule, its limit or count and position, never a value. */
export function refusalSentence(body: Refusal): string {
  if (body.type === "urn:pulse:problem:demo-read-only") return DEMO;
  if (body.type === "urn:pulse:problem:body-too-large") {
    return `The document is too large to import. ${body.detail ?? ""}`.trim();
  }
  if (body.type !== "urn:pulse:problem:sla-rule-not-valid") {
    const title = body.title ?? "The document was not imported";
    return body.detail ? `${title}: ${body.detail}` : title;
  }
  const limit = count(body.limit ?? 0);
  const found = count(body.count ?? 0);
  // "" is the whole document.
  const at = body.position === "" ? "the top of the document" : (body.position ?? "an unnamed place");
  switch (body.rule) {
    case "not_json":
      return "This is not a JSON document.";
    case "duplicate_member":
      return `An object at ${at} has the same member twice.`;
    case "wrong_shape":
      return `The value at ${at} is not what the format has there.`;
    case "unsupported_format":
      return "This is not a Pulse SLA rule of format version 1.";
    case "invalid_name":
      return (
        `A name at ${at} is empty, too long (limit ${limit} characters), begins or ends with a space, ` +
        "or holds a character that cannot be stored."
      );
    case "too_many_conditions":
      return `The rule has ${found} conditions; the limit is ${limit}.`;
    case "too_many_values":
      return `The condition at ${at} has ${found} values; the limit is ${limit}.`;
    case "duplicate_condition":
      return `The rule at ${at} names the same attribute, or the same value, twice.`;
    case "invalid_limit":
      return `The limit must be a whole number of seconds from 1 to ${limit}.`;
    case "same_activity":
      return "The clock cannot start and stop at the same activity.";
    default:
      return "This document is not accepted as an SLA rule.";
  }
}

export type Imported = { kind: "ok"; rule: SlaRule } | { kind: "refused"; sentence: string };

/** Imports a document as its bytes. A refusal keeps the members that the API sent. */
export async function importRule(document: string): Promise<Imported> {
  let response: Response;
  try {
    response = await fetch("/api/v1/sla-rules", {
      method: "POST",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: document,
      cache: "no-store",
    });
  } catch {
    return { kind: "refused", sentence: "The request could not be sent." };
  }
  const body: unknown = await response.json().catch(() => null);
  if (response.ok && body !== null) return { kind: "ok", rule: body as SlaRule };
  const refusal = (body ?? { title: response.statusText || "Request failed" }) as Refusal;
  return { kind: "refused", sentence: refusalSentence(refusal) };
}

// --- verdicts ------------------------------------------------------------------------------

export const WHAT_A_VERDICT_SAYS =
  "A verdict compares the recorded events with the rule. A breach shows that the record holds no end within " +
  "the limit; it does not show why, and a step can happen without being recorded.";
export const HOW_TIME_IS_COUNTED =
  "Time is counted around the clock, in UTC. Working hours, holidays and pauses are not taken into account.";
export const NO_COMPLIANCE = "No case could be decided, so there is no compliance figure.";
export const LIST_OR_OBJECT = "A value that is a list or an object is not compared and is counted as a change.";
export const CHANGED_CELL = `The value changes after the start. The rule reads the value at the start. ${LIST_OR_OBJECT}`;

/** The verdicts with their details, in the order in which the page links to their cases. */
export const VERDICTS: { verdict: SlaCase["verdict"]; detail: SlaCase["detail"]; label: string }[] = [
  { verdict: "met", detail: null, label: "Met" },
  { verdict: "breached", detail: "end_recorded", label: "Breached" },
  { verdict: "breached", detail: "end_not_recorded", label: "Breached, no end recorded" },
  { verdict: "open", detail: null, label: "Open" },
  { verdict: "undetermined", detail: "order", label: "Undetermined, order not recorded" },
  { verdict: "undetermined", detail: "attribute", label: "Undetermined, start not unique" },
  { verdict: "not_applicable", detail: "other_value", label: "Does not apply" },
  { verdict: "not_applicable", detail: "attribute_not_recorded", label: "Does not apply, value not recorded" },
  { verdict: "no_start", detail: null, label: "No start" },
];

export const verdictLabel = (verdict: string, detail: string | null): string =>
  VERDICTS.find((v) => v.verdict === verdict && v.detail === detail)?.label ??
  VERDICTS.find((v) => v.verdict === verdict)!.label;

type Activities = { start: string; end: string };

/** The sentence where a verdict is explained. */
export function verdictSentence(
  verdict: SlaCase["verdict"],
  detail: SlaCase["detail"],
  { start, end }: Activities,
  atStart = false,
): string {
  switch (verdict) {
    case "met":
      return atStart
        ? `A ${end} is recorded at the same instant as the first ${start}, and the next one within the limit, ` +
            "so the limit is met in whichever order they happened."
        : `The first ${end} after the first ${start} is recorded within the limit.`;
    case "breached":
      return detail === "end_not_recorded"
        ? `No ${end} is recorded after the first ${start}, and the case has a later record beyond the limit.`
        : `The first ${end} after the first ${start} is recorded later than the limit.`;
    case "open":
      return (
        `No ${end} is recorded after the first ${start}, and no record of the case lies beyond the limit. ` +
        "The log does not say what happened afterwards."
      );
    case "undetermined":
      return detail === "attribute"
        ? `Several ${start} are recorded at the first instant, and they differ on what the rule asks of a case. ` +
            "The log does not record whether the rule applies."
        : `A ${end} is recorded at the same instant as the first ${start}. If it came after, the limit is met; ` +
            "if it came before, it is not, or not yet. The log does not record which.";
    case "not_applicable":
      return detail === "attribute_not_recorded"
        ? `The first ${start} does not record what the rule asks for.`
        : `The first ${start} records another value.`;
    case "no_start":
      return `The case has no completed ${start}.`;
  }
}

/** The sentences that the verdict cell of a case carries. */
export function cellSentences(row: SlaCase, activities: Activities): string[] {
  const words: string[] = [];
  if (row.end_at_start_instant) {
    if (row.verdict === "met") words.push(verdictSentence("met", null, activities, true));
    else if (row.verdict === "undetermined" && row.detail === "order") {
      words.push(verdictSentence("undetermined", "order", activities));
    } else {
      words.push(`A ${activities.end} is recorded at the same instant as the first ${activities.start}.`);
    }
  }
  if (row.attribute_changed) words.push(CHANGED_CELL);
  return words;
}

/** "record 20, 2026-03-02 10:30:00": the time is in UTC, which the page says. */
export const recordAt = (record: number, at: string) => `record ${record}, ${instant(at).replace(" UTC", "")}`;

export function endWords(row: SlaCase): string {
  if (row.end_record !== null && row.ended_at !== null) return recordAt(row.end_record, row.ended_at);
  return row.last_record === null ? "" : `none recorded; last record ${row.last_record}`;
}

/**
 * The elapsed time beside the limit. `duration` rounds, so when it writes the two as the same
 * text both are written exactly: they read the same only when the elapsed time equals the limit,
 * which is within it (ADR-0049).
 */
export function elapsedWords(row: Pick<SlaCase, "elapsed_us">, within: number): string {
  if (row.elapsed_us === null) return "";
  const limit = within * 1_000_000;
  const [elapsed, allowed] = [duration(row.elapsed_us), duration(limit)];
  if (elapsed !== allowed) return `${elapsed} of ${allowed}`;
  return `${exactDuration(row.elapsed_us)} of ${exactDuration(limit)}`;
}

/** "Counts and denominators": the four groups are kept apart, and every number of cases opens them. */
export function verdictParts(id: string, result: SlaResult, start: string): Part[] {
  const of = (narrow: Narrow) => slaCasesHref(id, narrow);
  const by = (verdict: string, detail?: string) => of(detail ? { verdict, detail } : { verdict });
  const started = result.cases - result.no_start;
  const { other_value: other, attribute_not_recorded: missing } = result.not_applicable;
  const outside = other + missing;
  const unknown = result.undetermined_attribute;
  const { end_recorded: late, end_not_recorded: without } = result.breached_by;
  const parts: Part[] = [
    "Of ",
    link(counted(result.cases, "case"), of({})),
    `, ${count(started)} ${many(started, "has", "have")} a completed ${start} and `,
    link(result.no_start, by("no_start")),
    ` ${many(result.no_start, "has", "have")} none. The rule applies to `,
    link(result.applicable, of({ applies: "yes" })),
    " of them and does not apply to ",
    link(outside, of({ applies: "no" })),
    ": ",
    link(other, by("not_applicable", "other_value")),
    ` ${many(other, "records", "record")} another value, and `,
    link(missing, by("not_applicable", "attribute_not_recorded")),
    ` ${many(missing, "does", "do")} not record it.`,
  ];
  if (unknown > 0) {
    parts.push(
      " For ",
      link(counted(unknown, "case"), of({ applies: "not_recorded" })),
      " the log does not record whether the rule applies: several starts at the first instant differ.",
    );
  }
  parts.push(
    ` Of the ${count(result.applicable)}: `,
    link(result.met, by("met")),
    ` ${many(result.met, "is", "are")} met. `,
    link(result.breached, by("breached")),
    ` ${many(result.breached, "is", "are")} breached: `,
    link(late, by("breached", "end_recorded")),
    " with an end after the limit, ",
    link(without, by("breached", "end_not_recorded")),
    " without a recorded end. ",
    link(result.open, by("open")),
    ` ${many(result.open, "is", "are")} open. `,
    link(result.undetermined_order, by("undetermined", "order")),
    ` ${many(result.undetermined_order, "is", "are")} undetermined because an order is not recorded.`,
  );
  return parts;
}

/** A sentence for each side on which an attribute of the rule changes inside a case. */
export function changedParts(id: string, result: SlaResult): Part[][] {
  const { applicable, not_applicable: outside } = result.changed;
  const side = (applies: string) => slaCasesHref(id, { applies, attribute_changed: true });
  const said: Part[][] = [];
  if (applicable > 0) {
    said.push([
      "In ",
      link(applicable, side("yes")),
      ` of the `,
      link(result.applicable, slaCasesHref(id, { applies: "yes" })),
      ` cases the value changes after the start. The rule reads the value at the start. ${LIST_OR_OBJECT}`,
    ]);
  }
  if (outside > 0) {
    const all = result.not_applicable.other_value + result.not_applicable.attribute_not_recorded;
    said.push([
      "In ",
      link(outside, side("no")),
      " of the ",
      link(all, slaCasesHref(id, { applies: "no" })),
      " cases that the rule does not apply to, the value changes after the start; they stay outside the rule " +
        `for the same reason. ${LIST_OR_OBJECT}`,
    ]);
  }
  return said;
}

/** The rate and the range are two statements; the cases of unknown applicability are in neither. */
export function complianceParts(id: string, result: SlaResult): Part[][] {
  const { met, decided, applicable, at_least: low, at_most: high, may_belong: may } = result.compliance;
  const of = (narrow: Narrow) => slaCasesHref(id, narrow);
  const said: Part[][] = [];
  if (decided === 0) {
    said.push([NO_COMPLIANCE]);
  } else {
    said.push([
      link(met, of({ verdict: "met" })),
      ` of ${count(decided)} decided ${many(decided, "case is", "cases are")} met.`,
    ]);
    if (result.open === 0 && result.undetermined_order === 0) {
      said.push(["No case is open or undetermined for an order, so this is also the share of all cases the rule applies to."]);
    } else {
      said.push([
        "Counting the ",
        link(result.open, of({ verdict: "open" })),
        " open cases and the ",
        link(result.undetermined_order, of({ verdict: "undetermined", detail: "order" })),
        ` undetermined for an order either way, between ${count(low)} and ${count(high)} of the `,
        link(applicable, of({ applies: "yes" })),
        ` cases the rule applies to are met.`,
      ]);
    }
  }
  if (may > 0) {
    said.push([
      link(may, of({ applies: "not_recorded" })),
      ` more ${many(may, "case may belong", "cases may belong")} to the rule; ` +
        `${many(may, "it is", "they are")} not counted here.`,
    ]);
  }
  return said;
}

// --- the cases of an evaluation ------------------------------------------------------------

export function readSlaNarrow(query: AddressQuery) {
  const values = {
    verdict: (v: string) => VERDICTS.some((x) => x.verdict === v),
    detail: (v: string) => VERDICTS.some((x) => x.detail === v),
    applies: (v: string) => ["yes", "no", "not_recorded"].includes(v),
    attribute_changed: (v: string) => v === "true",
  };
  const controls = { attribute_changed: "changed value" };
  const { narrow, unreadable } = readValues(query, values, controls);
  if (unreadable.length === 0) {
    const { verdict, detail, applies, attribute_changed: changed } = narrow;
    const bad =
      (detail !== undefined && !VERDICTS.some((x) => x.verdict === verdict && x.detail === detail)) ||
      (verdict !== undefined && (applies !== undefined || changed !== undefined)) ||
      (changed !== undefined && (applies === undefined || applies === "not_recorded"));
    if (bad) unreadable.push(...Object.keys(narrow).map((name) => (name === "attribute_changed" ? "changed value" : name)));
  }
  return { narrow, unreadable };
}

export function slaNarrowSentence(narrow: Record<string, string>): string {
  const { verdict, detail, applies, attribute_changed: changed } = narrow;
  if (verdict) {
    const label = detail
      ? verdictLabel(verdict, detail)
      : verdict === "breached"
        ? "Breached"
        : verdict === "undetermined"
          ? "Undetermined"
          : verdict === "not_applicable"
            ? "Does not apply"
            : verdictLabel(verdict, null);
    return `Cases with the verdict: ${label}`;
  }
  const side: Record<string, string> = {
    yes: "Cases the rule applies to",
    no: "Cases the rule does not apply to",
    not_recorded: "Cases for which the log does not record whether the rule applies",
  };
  if (applies) return `${side[applies]}${changed ? ", whose value changes after the start" : ""}`;
  return "All cases";
}
