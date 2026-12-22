/** The filter of a variant page as it is written in the address (ADR-0041), and its numbers. */

import type { CaseFilterInput, CaseFilterView, VariantComparisonItem } from "./api";
import { count, counted, share } from "./format";

export type CaseFilter = {
  from: string | null;
  to: string | null;
  starts_with: string[];
  ends_with: string[];
};

export type Query = Record<string, string | string[] | undefined>;

export const NO_FILTER: CaseFilter = { from: null, to: null, starts_with: [], ends_with: [] };

export const MAX_NAMES = 50;
const MAX_NAME_LENGTH = 4096;
export const OUTCOMES = ["selected", "borderline", "without_steps", "out"] as const;
export type Outcome = (typeof OUTCOMES)[number];

// RFC 3339 with an offset and at most six fractional digits, as the API reads it.
const TIME = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,6})?(Z|[+-](\d{2}):(\d{2}))$/;

/** Whether a time names an instant that exists. */
export function readableTime(value: string): boolean {
  const found = TIME.exec(value);
  if (!found) return false;
  const [, year, month, day, hour, minute, second] = found.map(Number);
  const date = new Date(Date.UTC(2000, 0, 1));
  date.setUTCFullYear(year!, month! - 1, day);
  return (
    year! >= 1 &&
    date.getUTCMonth() === month! - 1 &&
    date.getUTCDate() === day &&
    hour! < 24 &&
    minute! < 60 &&
    second! < 60 &&
    Number(found[9] ?? 0) < 24 &&
    Number(found[10] ?? 0) < 60
  );
}

/** A comparable key of a readable time: microseconds since the epoch. */
function microseconds(value: string): bigint {
  const fraction = /\.(\d+)/.exec(value)?.[1] ?? "";
  const whole = Date.parse(value.replace(/\.\d+/, ""));
  return BigInt(whole) * 1000n + BigInt(fraction.padEnd(6, "0"));
}

export function isBefore(from: string, to: string): boolean {
  return microseconds(from) < microseconds(to);
}

function values(query: Query, name: string): string[] {
  const value = query[name];
  return value === undefined ? [] : Array.isArray(value) ? value : [value];
}

/** The filter of an address, or the controls whose values cannot be read. */
export function readFilter(query: Query): { filter: CaseFilter; unreadable: string[] } {
  const filter: CaseFilter = { from: null, to: null, starts_with: [], ends_with: [] };
  const unreadable: string[] = [];
  for (const [name, label] of [
    ["from", "From"],
    ["to", "To"],
  ] as const) {
    const given = values(query, name);
    if (given.length === 0) continue;
    if (given.length === 1 && readableTime(given[0]!)) filter[name] = given[0]!;
    else unreadable.push(label);
  }
  for (const [name, label] of [
    ["starts_with", "First step"],
    ["ends_with", "Last step"],
  ] as const) {
    const given = values(query, name);
    if (given.length === 0) continue;
    if (given.length <= MAX_NAMES && given.every((v) => v !== "" && v.length <= MAX_NAME_LENGTH)) {
      filter[name] = [...new Set(given)];
    } else unreadable.push(label);
  }
  if (filter.from && filter.to && !isBefore(filter.from, filter.to)) unreadable.push("To");
  return { filter, unreadable };
}

export function hasFilter(filter: CaseFilter): boolean {
  return Boolean(filter.from || filter.to || filter.starts_with.length || filter.ends_with.length);
}

export function filterParams(filter: CaseFilter): URLSearchParams {
  const params = new URLSearchParams();
  if (filter.from) params.set("from", filter.from);
  if (filter.to) params.set("to", filter.to);
  for (const name of filter.starts_with) params.append("starts_with", name);
  for (const name of filter.ends_with) params.append("ends_with", name);
  return params;
}

/** A path with a query, without a lone question mark. */
export function withQuery(path: string, params: URLSearchParams): string {
  const query = params.toString();
  return query ? `${path}?${query}` : path;
}

/** The cases of a grouping under a filter, narrowed by the list parameters of the API. */
export function casesHref(
  groupingId: string,
  filter: CaseFilter,
  narrow: Record<string, string | number> = {},
): string {
  const params = filterParams(filter);
  for (const [name, value] of Object.entries(narrow)) params.set(name, String(value));
  return withQuery(`/variants/${groupingId}/cases`, params);
}

export function eventsHref(datasetId: string, caseId: string): string {
  return `/datasets/${datasetId}?${new URLSearchParams({ case: caseId })}#events`;
}

/** What the form shows for a time of the address: UTC, without the letters of RFC 3339. */
export function timeToField(value: string | null): string {
  if (!value) return "";
  const fraction = /\.\d+/.exec(value)?.[0] ?? "";
  const whole = new Date(value.replace(/\.\d+/, ""));
  return `${whole.toISOString().slice(0, 19).replace("T", " ")}${fraction}`;
}

/** A typed UTC time ("2026-03-02", "2026-03-02 09:00[:00[.5]]") as RFC 3339, or null. */
export function timeFromField(text: string): string | null {
  const found = /^(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2})(:\d{2}(?:\.\d{1,6})?)?)?Z?$/.exec(
    text.trim(),
  );
  if (!found) return null;
  const value = `${found[1]}T${found[2] ?? "00:00"}${found[3] ?? ":00"}Z`;
  return readableTime(value) ? value : null;
}

/**
 * A boundary as it is applied: with its microseconds when it has any, and a midnight as its
 * date alone. The spaces do not break, so that a date and its time stay on one line.
 */
function boundary(value: string): string {
  const time = timeToField(value).replace(/\.0+$/, "").replace(/ 00:00:00$/, "");
  return `${time} UTC`.replaceAll(" ", "\u00a0");
}

/** A filter in words, for the head of a list. */
export function describeFilter(filter: CaseFilter): string {
  const parts: string[] = [];
  if (filter.from) parts.push(`started at or after ${boundary(filter.from)}`);
  if (filter.to) parts.push(`started before ${boundary(filter.to)}`);
  if (filter.starts_with.length) parts.push(`first step ${filter.starts_with.join(" or ")}`);
  if (filter.ends_with.length) parts.push(`last step ${filter.ends_with.join(" or ")}`);
  return parts.join(", ");
}

// --- comparisons ----------------------------------------------------------------------------

/** A stored definition, as a filter of the pages. */
export function toCaseFilter(view: CaseFilterView): CaseFilter {
  return {
    from: view.period?.from ?? null,
    to: view.period?.to ?? null,
    starts_with: view.starts_with ?? [],
    ends_with: view.ends_with ?? [],
  };
}

/** The request body of one side: a condition that is not set is left out. */
export function toFilterInput(filter: CaseFilter): CaseFilterInput {
  const input: CaseFilterInput = {};
  if (filter.from || filter.to) input.period = { from: filter.from, to: filter.to };
  if (filter.starts_with.length) input.starts_with = filter.starts_with;
  if (filter.ends_with.length) input.ends_with = filter.ends_with;
  return input;
}

/** The cases a definition selects, in words that follow a noun: "all cases", "cases that …". */
export function describeCases(filter: CaseFilter): string {
  const times: string[] = [];
  if (filter.from) times.push(`at or after ${boundary(filter.from)}`);
  if (filter.to) times.push(`before ${boundary(filter.to)}`);
  const parts: string[] = [];
  if (times.length) parts.push(`that started ${times.join(" and ")}`);
  if (filter.starts_with.length) parts.push(`with first step ${filter.starts_with.join(" or ")}`);
  if (filter.ends_with.length) parts.push(`with last step ${filter.ends_with.join(" or ")}`);
  return parts.length ? `cases ${parts.join(", ")}` : "all cases";
}

export const CHANGES = ["common", "only_in_a", "only_in_b", "undetermined", "not_checked"] as const;
export type Change = VariantComparisonItem["change"];

/** The rows of one class, or of the common variants that are certain or unsure. */
export type ClassChoice = { change?: Change; unsure?: boolean };

export function classParams({ change, unsure }: ClassChoice): URLSearchParams {
  const params = new URLSearchParams();
  if (change) params.set("change", change);
  if (unsure !== undefined) params.set("unsure", String(unsure));
  return params;
}

/** The class narrowing of an address, or the parameters that cannot be read. */
export function readClass(query: Query): { choice: ClassChoice; unreadable: string[] } {
  const choice: ClassChoice = {};
  const unreadable: string[] = [];
  if (query.change !== undefined) {
    const known = CHANGES.find((item) => item === query.change);
    if (known) choice.change = known;
    else unreadable.push("change");
  }
  if (query.unsure !== undefined) {
    if (query.unsure === "true" || query.unsure === "false") choice.unsure = query.unsure === "true";
    else unreadable.push("unsure");
  }
  // One spelling for each list. Only common variants can be unsure.
  if (choice.change && choice.change !== "common") {
    if (choice.unsure) unreadable.push("unsure");
    delete choice.unsure;
  } else if (choice.change && choice.unsure) delete choice.change;
  return { choice, unreadable };
}

/**
 * Whether the words new and disappeared may be used. A side without a selected case would
 * make every variant of the other side one of them for that reason alone (G1-8).
 */
export function mayReadAsChange(comparison: {
  reads_as_change: boolean;
  totals_a: { selected: number };
  totals_b: { selected: number };
}): boolean {
  return comparison.reads_as_change && comparison.totals_a.selected > 0 && comparison.totals_b.selected > 0;
}

/** A class in words. "New" and "disappeared" only where the comparison reads as a change. */
export function classWords(change: Change, unsure: boolean, readsAsChange: boolean): string {
  switch (change) {
    case "common":
      return unsure ? "in both, if the order is right" : "in both";
    case "only_in_a":
      return readsAsChange ? "disappeared" : "only in A";
    case "only_in_b":
      return readsAsChange ? "new" : "only in B";
    case "undetermined":
      return "undetermined";
    case "not_checked":
      return "not checked";
  }
}

/** The change of share from A to B in percentage points, from the four counts. */
export function shareDifference(aCases: number, a: number, bCases: number, b: number): string {
  const difference = bCases * a - aCases * b;
  if (difference === 0) return "0 pp";
  const sign = difference > 0 ? "+" : "−";
  const tenths = Math.round((Math.abs(difference) * 1000) / (a * b));
  if (tenths === 0) return `${sign}<0.1 pp`;
  return `${sign}${tenths % 10 === 0 ? tenths / 10 : (tenths / 10).toFixed(1)} pp`;
}

export function caseDifference(aCases: number, bCases: number): string {
  const difference = bCases - aCases;
  if (difference === 0) return counted(0, "case");
  const sign = difference > 0 ? "+" : "−";
  return `${sign}${count(Math.abs(difference))} ${Math.abs(difference) === 1 ? "case" : "cases"}`;
}

export const SIDES = [
  "a",
  "b",
  "both",
  "neither",
  "borderline_a",
  "borderline_b",
  "without_steps_a",
  "without_steps_b",
  "out_a",
  "out_b",
] as const;
export type Side = (typeof SIDES)[number];

/** The cases of one side of a comparison, narrowed by variant or order. */
export function comparisonCasesHref(
  comparisonId: string,
  side: Side,
  narrow: Record<string, string | number> = {},
): string {
  const params = new URLSearchParams({ side });
  for (const [name, value] of Object.entries(narrow)) params.set(name, String(value));
  return `/variant-comparisons/${comparisonId}/cases?${params}`;
}

/**
 * A share on the variant pages: one that rounds to 0% but is not zero reads "<0.1%", and one
 * under the whole that rounds to 100% reads ">99.9%".
 */
export function variantShare(part: number, whole: number): string {
  if (part > 0 && whole > 0 && Math.round((part * 1000) / whole) === 0) return "<0.1%";
  if (part < whole && Math.round((part * 1000) / whole) === 1000) return ">99.9%";
  return share(part, whole);
}

export function ordinal(value: number): string {
  const tens = value % 100;
  const suffix =
    tens >= 11 && tens <= 13 ? "th" : (["th", "st", "nd", "rd"][value % 10] ?? "th");
  return `${value}${suffix}`;
}
