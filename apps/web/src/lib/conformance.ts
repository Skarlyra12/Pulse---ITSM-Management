/** The words, addresses and requests of the conformance pages (ADR-0044 to ADR-0046). */

import type { ConformanceResultSummary, ReferenceModel, ReferenceModelProblem } from "./api";
import { count, counted } from "./format";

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

// --- words -----------------------------------------------------------------------------------

/** What a verdict is about (owner, G1): under every verdict paragraph. */
export const WHAT_A_VERDICT_SAYS =
  "A verdict compares the recorded events with the model. A deviating case shows that the record and the " +
  "model differ; it does not show that the work itself went wrong, because a step can happen without being recorded.";

export const NO_FITNESS = "No case could be decided, so there is no fitness figure.";

/** The verdicts of a stored result, as one line of a list. */
export function summaryWords(result: ConformanceResultSummary): string {
  return (
    `${count(result.conforming)} conforming, ${count(result.deviating)} deviating, ` +
    `${count(result.undetermined)} undetermined of ${counted(result.cases_with_steps, "case")} with a completed activity`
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
  /** A later version may name a third limit: it gets the neutral sentence. */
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
