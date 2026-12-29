/** The words, addresses and requests of the conformance pages (ADR-0044 to ADR-0046). */

import type { ConformanceResultSummary, ReferenceModel, ReferenceModelProblem } from "./api";
import { count, counted } from "./format";
import { ordinal } from "./variants";

// --- addresses -------------------------------------------------------------------------------

type Narrow = Record<string, string | boolean>;

function withNarrow(path: string, narrow: Narrow): string {
  const params = new URLSearchParams();
  for (const [name, value] of Object.entries(narrow)) params.set(name, String(value));
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

export const resultHref = (resultId: string) => `/conformance/${resultId}`;
export const modelHref = (modelId: string) => `/reference-models/${modelId}`;
export const casesHref = (resultId: string, narrow: Narrow = {}) =>
  withNarrow(`/conformance/${resultId}/cases`, narrow);
export const activitiesHref = (resultId: string, narrow: Narrow = {}) =>
  withNarrow(`/conformance/${resultId}/activities`, narrow);
/** The forms table is a section of the result page, and its narrowing is in that page's address. */
export const formsHref = (resultId: string, narrow: Narrow = {}) =>
  `${withNarrow(`/conformance/${resultId}`, narrow)}#forms`;

export const formHref = (resultId: string, number: number) => `/conformance/${resultId}/forms/${number}`;
export const caseHref = (resultId: string, caseId: string) =>
  `/conformance/${resultId}/case?${new URLSearchParams({ case: caseId })}`;

// --- the narrowing in an address -------------------------------------------------------------

export type AddressQuery = Record<string, string | string[] | undefined>;

const VALUES: Record<string, (value: string) => boolean> = {
  verdict: (value) => ["conforming", "deviating", "undetermined", "without_steps"].includes(value),
  reason: (value) => value === "order" || value === "limit",
  limit_scope: (value) => value === "form" || value === "result",
  may_be_incomplete: (value) => value === "true" || value === "false",
  not_listed: (value) => value === "form" || value === "result",
  with_other_events: (value) => value === "true" || value === "false",
  form: (value) => /^[1-9]\d{0,8}$/.test(value),
  activity: (value) => value !== "",
  kind: (value) => value === "extra" || value === "missing",
  deviating: (value) => value === "true" || value === "false",
  in_model: (value) => value === "true" || value === "false",
  in_log: (value) => value === "true" || value === "false",
};

const CONTROLS: Record<string, string> = {
  limit_scope: "limit scope",
  may_be_incomplete: "mark",
  not_listed: "not listed",
  with_other_events: "other events",
  in_model: "in model",
  in_log: "in log",
};

/** The parameters of a list that the address names, and the controls whose value cannot be read. */
export function readNarrow(query: AddressQuery, names: readonly string[]) {
  const narrow: Record<string, string> = {};
  const unreadable: string[] = [];
  for (const name of names) {
    const value = query[name];
    if (value === undefined) continue;
    if (typeof value === "string" && VALUES[name]?.(value)) narrow[name] = value;
    else unreadable.push(CONTROLS[name] ?? name);
  }
  // One of the two without the other names no list.
  if (names.includes("activity") && (query.activity === undefined) !== (query.kind === undefined)) {
    unreadable.push(query.kind === undefined ? "kind" : "activity");
  }
  return { narrow, unreadable };
}

/**
 * The controls of a cases address whose combination no sentence describes. A sentence says
 * one narrowing by verdict, one by form or one by activity, or two of these joined; the two
 * narrowings by other events stand alone.
 */
export function undescribed(narrow: Record<string, string>): string[] {
  const has = (...names: string[]) => names.filter((name) => narrow[name] !== undefined);
  const { verdict, reason } = narrow;
  const byVerdict = has("verdict", "reason", "limit_scope", "may_be_incomplete", "not_listed");
  // The verdict that each of the other parameters belongs to.
  const implied = [
    ...has("reason", "limit_scope").map(() => "undetermined"),
    ...has("may_be_incomplete", "not_listed").map(() => "deviating"),
  ];
  const clash =
    implied.some((other) => other !== (verdict ?? implied[0])) ||
    (reason === "order" && narrow.limit_scope !== undefined) ||
    (narrow.may_be_incomplete !== undefined && narrow.not_listed !== undefined);
  const byActivity = has("activity", "kind");
  const groups = [byVerdict, has("form"), byActivity].filter((group) => group.length > 0);
  let named: string[] = [];
  if (narrow.with_other_events !== undefined && Object.keys(narrow).length > 1) named = Object.keys(narrow);
  else if (clash) named = byVerdict;
  else if (groups.length > 2) named = groups.flat();
  return named.map((name) => CONTROLS[name] ?? name);
}

// --- words -----------------------------------------------------------------------------------

/** What a reader of one form or case sees of its verdict. */
export type Judged = {
  verdict: "conforming" | "deviating" | "undetermined" | null;
  reason: "order" | "limit" | null;
  limit_scope: "form" | "result" | null;
  may_be_incomplete: boolean | null;
};

export const STEPS_AT_ONE_INSTANT = "Steps joined by + were recorded at the same instant. Their order is not recorded.";
export const ONE_EXPLANATION =
  "This is one explanation with the fewest changes. Another can be equally short. The number of changes is exact; " +
  "which step is named, and where a missing step is placed, follows a fixed rule.";
export const SHARED_INSTANT =
  "Steps recorded at the same instant are shown together. The explanation does not say in which order they happened: " +
  "the log does not record it.";

/** The verdict in words, with its reason or mark, and the scope of a limit. */
export function verdictLabel(judged: Judged): string {
  if (judged.verdict === null) return "Not assessed";
  if (judged.verdict === "conforming") return "Conforming";
  if (judged.verdict === "deviating") {
    return `Deviating, ${judged.may_be_incomplete ? "may be incomplete" : "cannot be completed"}`;
  }
  if (judged.reason === "order") return "Undetermined, order not recorded";
  return `Undetermined, not checked: limit for ${judged.limit_scope === "form" ? "one form" : "all checks"}`;
}

/** The sentences where a verdict is explained. `check` holds the two limits of the result. */
export function verdictSentences(judged: Judged, check: { per_form: number; per_result: number }): string[] {
  switch (judged.verdict) {
    case null:
      return ["This case has no completed activity."];
    case "conforming":
      return ["Every order that the log allows for this case is a run of the model."];
    case "deviating":
      return [
        "No order that the log allows for this case is a run of the model.",
        judged.may_be_incomplete
          ? "In at least one order that the log allows, the steps so far are the beginning of a run of the model, " +
            "but no order reaches an end of it. The case may be unfinished, or its last steps may be missing."
          : "In no order that the log allows are the recorded steps the beginning of a run of the model, " +
            "whatever comes later.",
      ];
    case "undetermined": {
      const why =
        judged.reason === "order"
          ? "Some orders of its same-instant steps are runs of the model and others are not. " +
            "The log does not record which order it was."
          : judged.limit_scope === "form"
            ? `The check of this form's orders needs more than the limit of ${count(check.per_form)} pairs.`
            : `The limit for all checks of this result (${count(check.per_result)} pairs) was used up before this form.`;
      return ["The log does not decide.", why];
    }
  }
}

/** Why a deviating form has no deviations listed: the limit, with its scope. */
export function notListedSentence(scope: "form" | "result", alignment: { per_form: number; per_result: number }): string {
  return (
    "Deviating. Its deviations are not listed: " +
    (scope === "form"
      ? `this form is larger than the limit for one explanation (${count(alignment.per_form)}).`
      : `the limit for all explanations of this result (${count(alignment.per_result)}) was used up.`)
  );
}

const ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth"];

type Move = {
  place: number;
  kind: "synchronous" | "extra" | "missing";
  activity: string;
  /** Null for a missing move, which reads no step. */
  instant: number | null;
};

/**
 * The order inside an instant, as on the form line: by name, because the log records none. By
 * code point, which is the order of the UTF-8 bytes that the API uses; `<` on strings is not.
 */
export function byName(a: { activity: string }, b: { activity: string }): number {
  const shared = Math.min(a.activity.length, b.activity.length);
  for (let at = 0; at < shared; at += 1) {
    const difference = a.activity.codePointAt(at)! - b.activity.codePointAt(at)!;
    if (difference !== 0) return difference;
  }
  return a.activity.length - b.activity.length;
}

/**
 * The deviations of an alignment in words. A neighbour of a missing step is named as its
 * instant, never as one step of it. `complete` is false while more moves are to be loaded:
 * a sentence that a later move could change is then left out.
 */
export function deviationSentences(moves: Move[], complete: boolean): { place: number; words: string }[] {
  const read = moves.filter((move) => move.kind !== "missing");
  const total = new Map<string, number>();
  for (const move of read) total.set(move.activity, (total.get(move.activity) ?? 0) + 1);
  // The last instant that is loaded may continue on the next page.
  const open = complete ? null : (read.at(-1)?.instant ?? null);
  const named = (instant: number) =>
    read
      .filter((move) => move.instant === instant)
      .sort(byName)
      .map((move) => move.activity)
      .join(" + ");
  const seen = new Map<string, number>();
  const found: { place: number; words: string }[] = [];
  let previous: number | null = null;
  moves.forEach((move, index) => {
    if (move.kind !== "missing") {
      const times = (seen.get(move.activity) ?? 0) + 1;
      seen.set(move.activity, times);
      previous = move.instant;
      // A step of the open instant is not on the line yet: its sentence waits with it.
      if (move.kind === "extra" && (complete || move.instant !== open)) {
        const repeated = (total.get(move.activity) ?? 0) > 1;
        if (!repeated && !complete) return;
        const which = ORDINALS[times - 1] ?? ordinal(times);
        found.push({ place: move.place, words: `extra: ${repeated ? `the ${which} ` : ""}${move.activity}` });
      }
      return;
    }
    const next = moves.slice(index + 1).find((other) => other.kind !== "missing")?.instant ?? null;
    if (!complete && (next === null || next === open || previous === open)) return;
    const where =
      previous !== null && next !== null
        ? previous === next
          ? `, among ${named(next)}`
          : `, between ${named(previous)} and ${named(next)}`
        : previous !== null
          ? `, after ${named(previous)}, at the end`
          : next !== null
            ? `, before ${named(next)}, at the start`
            : "";
    found.push({ place: move.place, words: `missing: ${move.activity}${where}` });
  });
  return found;
}

/**
 * A deviation of one case, with the record it names, as the events table writes it.
 *
 * The log records no order inside an instant, and the page of a case knows only whether the
 * case has an instant of several steps (`shared`), not whether the two records beside a
 * missing step are in it. Where it has one, the two records are named without a word of order.
 */
export function caseDeviationSentence(
  deviation: {
    kind: "extra" | "missing";
    activity: string;
    record: number | null;
    before_record: number | null;
    after_record: number | null;
  },
  shared: boolean,
): string {
  const { kind, activity, record, before_record: before, after_record: after } = deviation;
  if (kind === "extra") return `extra: ${activity}, record ${record}`;
  if (before !== null && after !== null) {
    return shared
      ? `missing: ${activity}, next to record ${before} and record ${after}`
      : `missing: ${activity}, between record ${before} and record ${after}`;
  }
  if (before !== null) return `missing: ${activity}, after record ${before}`;
  if (after !== null) return `missing: ${activity}, before record ${after}`;
  return `missing: ${activity}`;
}

/** What a verdict is about (owner, G1): under every verdict paragraph. */
export const WHAT_A_VERDICT_SAYS =
  "A verdict compares the recorded events with the model. A deviating case shows that the record and the " +
  "model differ; it does not show that the work itself went wrong, because a step can happen without being recorded.";

export const NO_FITNESS = "No case could be decided, so there is no fitness figure.";

/**
 * The verdicts of a stored result, as one line of a list. The mark of the deviating cases and the
 * reasons of the undetermined ones are counted wherever those cases are (ADR-0045).
 */
export function summaryWords(result: ConformanceResultSummary): string {
  const { deviating, deviating_may_be_incomplete: incomplete, undetermined } = result;
  const marks =
    deviating === 0
      ? ""
      : ` (${count(incomplete)} may be incomplete, ${count(deviating - incomplete)} cannot be completed)`;
  const reasons =
    undetermined === 0
      ? ""
      : ` (${count(result.undetermined_order)} order not recorded, ${count(result.undetermined_limit)} not checked)`;
  return (
    `${count(result.conforming)} conforming, ${count(deviating)} deviating${marks}, ` +
    `${count(undetermined)} undetermined${reasons} of ${counted(result.cases_with_steps, "case")} with a completed activity`
  );
}

export function modelCountsWords(model: ReferenceModel): string {
  return (
    `${counted(model.activities, "activity", "activities")}, ${counted(model.blocks, "block")}, ` +
    `${counted(model.states, "state")}; the shortest run has ${counted(model.shortest_run, "step")}`
  );
}

/** Why a model stays: the sentence on its results first, then the one on a live check. */
export function inUseWords(model: ReferenceModel): string[] {
  const words: string[] = [];
  if (model.results > 0) {
    words.push(
      `This model has ${counted(model.results, "result")}. A result leaves only with its dataset, ` +
        "so the model cannot be deleted before them.",
    );
  }
  // A model that is not deletable and has no result is named by a job.
  if (model.live_jobs > 0 || words.length === 0) {
    words.push("A check against this model is waiting or running, so the model cannot be deleted yet.");
  }
  return words;
}

// --- refusals --------------------------------------------------------------------------------

const DEMO = "urn:pulse:problem:demo-read-only";

type RefusalBody = Partial<Omit<ReferenceModelProblem, "rule" | "exceeded">> & {
  rule?: string;
  /** A later version may name another limit: it gets the neutral sentence. */
  exceeded?: string | null;
};

/**
 * Why a document was refused, in a sentence: the rule, the limit or count and the position
 * the API sent, and never a name from the document.
 */
export function refusalSentence(body: RefusalBody): string {
  if (body.type === DEMO) return "This demo shows prepared results only";
  if (body.type === "urn:pulse:problem:body-too-large") {
    return `The document is too large to import. ${body.detail ?? ""}`.trim();
  }
  if (body.type !== "urn:pulse:problem:reference-model-not-valid") {
    const title = body.title ?? "The document was not imported";
    return body.detail ? `${title}: ${body.detail}` : title;
  }
  const limit = body.limit === null || body.limit === undefined ? null : count(body.limit);
  // "" is the whole document.
  const position = body.position === "" ? "the top of the document" : (body.position ?? null);
  const at = position === null ? "" : ` at ${position}`;
  switch (body.rule) {
    case "not_json":
      return "This is not a JSON document.";
    case "duplicate_member":
      return `An object${at} has the same member twice.`;
    case "wrong_shape":
      return `The object${at} is not a block of the format.`;
    case "unsupported_format":
      return "This is not a Pulse process model of format version 1.";
    case "invalid_name":
      return `A name${at} is empty, too long (limit ${limit} characters) or holds a character that cannot be stored.`;
    case "too_many_blocks":
      return `The model has ${count(body.count ?? 0)} blocks; the limit is ${limit}.`;
    case "too_deep":
      return `Blocks nest deeper than the limit of ${limit}.`;
    case "empty_block":
      return `The block${at} has no part.`;
    case "empty_repetition":
      return `The repetition${at} repeats something that may be empty. Write it as an optional repetition.`;
    case "too_many_states":
      if (body.exceeded === "built_states") {
        return `The model is too large to build: it needs more than ${limit} states. Parallel blocks multiply them.`;
      }
      if (body.exceeded === "transitions") {
        return (
          `The model is too large to build: it needs more than ${limit} links between its states. ` +
          "Parallel blocks and long choices multiply them."
        );
      }
      if (body.exceeded === "state_size") {
        return (
          `The model is too large to build: one of its states would hold more than ${limit} activities. ` +
          "Parallel branches that begin with the same activity multiply them, and so does a repetition inside a repetition."
        );
      }
      return limit === null
        ? "The model is too large to build."
        : `The model is too large to build: a limit of ${limit} was passed.`;
    default:
      return "This document is not accepted as a reference model.";
  }
}

export type Imported = { kind: "ok"; model: ReferenceModel } | { kind: "refused"; sentence: string };

/** Imports a document as its bytes. A refusal keeps the members that the API sent. */
export async function importModel(document: string): Promise<Imported> {
  let response: Response;
  try {
    response = await fetch("/api/v1/reference-models", {
      method: "POST",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: document,
      cache: "no-store",
    });
  } catch {
    return { kind: "refused", sentence: "The request could not be sent." };
  }
  const body: unknown = await response.json().catch(() => null);
  if (response.ok && body !== null) return { kind: "ok", model: body as ReferenceModel };
  const refusal = (body ?? { title: response.statusText || "Request failed" }) as RefusalBody;
  return { kind: "refused", sentence: refusalSentence(refusal) };
}
