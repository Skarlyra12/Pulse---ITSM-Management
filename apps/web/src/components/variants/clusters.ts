/**
 * The words of "Similar variants" (ADR-0042). A group guarantees one thing: each variant is
 * within the chosen number of steps of the first one. Nothing here may say more than that.
 */

import type { VariantChange, VariantClustering } from "@/lib/api";
import type { Query } from "@/lib/variants";
import { count, counted } from "@/lib/format";

export const THRESHOLDS = [1, 2, 3] as const;
export type Threshold = (typeof THRESHOLDS)[number];

export const REASONS = ["too_rare", "too_long", "alone"] as const;
export type Reason = (typeof REASONS)[number];

/** The threshold of an address: 1 when it names none, null when it cannot be read. */
export function readThreshold(query: Query): Threshold | null {
  if (query.max_edits === undefined) return 1;
  return THRESHOLDS.find((value) => String(value) === query.max_edits) ?? null;
}

export function ruleSentence(threshold: number): string {
  return `From the most frequent variant down, each one joins the nearest group whose first variant differs from it by at most ${counted(threshold, "added, removed or replaced step", "added, removed or replaced steps")}, or starts a group of its own`;
}

export function guaranteeSentence(threshold: number): string {
  return `Every variant is within ${counted(threshold, "step")} of the first one of its group. Two others in a group can be up to ${counted(2 * threshold, "step")} apart.`;
}

export function totalVariants({ scope }: Pick<VariantClustering, "scope">): number {
  return scope.taking_part.variants + scope.too_long.variants + scope.too_rare.variants + scope.alone.variants;
}

export function unavailableSentence(
  reason: NonNullable<VariantClustering["unavailable"]>,
  { max_steps, max_variants, min_cases }: Pick<VariantClustering, "max_steps" | "max_variants" | "min_cases">,
): string {
  if (reason === "too_few_variants") {
    return `Similar variants are not available: fewer than two variants have at most ${counted(max_steps, "step")}`;
  }
  return `Similar variants are not available: to keep at most ${counted(max_variants, "variant")}, those with fewer than ${counted(min_cases, "case")} are left out, and fewer than two are then left. Variants with equal numbers of cases are never separated`;
}

/** What one reason left out, after its number of variants: "with 4 cases are left out …". */
export function leftOutSentence(
  reason: Reason,
  part: { variants: number; cases: number },
  { max_steps, min_cases }: Pick<VariantClustering, "max_steps" | "min_cases">,
): string {
  const verb = part.variants === 1 ? "is" : "are";
  const cases = `with ${counted(part.cases, "case")} ${verb}`;
  if (reason === "too_rare") {
    return `${cases} left out as rare: fewer than ${counted(min_cases, "case")}${part.variants === 1 ? "" : " each"}`;
  }
  if (reason === "too_long") return `${cases} left out as long: more than ${counted(max_steps, "step")}`;
  return `${cases} left alone, with nothing to be compared with`;
}

/** The changes from the first variant of a group to another, one sentence for each. */
export function changeSentences(changes: VariantChange[]): string[] {
  const sentences: string[] = [];
  let lastStep = 0; // the last step of the first variant that was passed
  let added: string[] = [];
  const flush = () => {
    if (added.length === 0) return;
    const where = lastStep === 0 ? "before step 1" : `after step ${count(lastStep)}`;
    sentences.push(`adds ${added.join(", then ")} ${where}`);
    added = [];
  };
  for (const change of changes) {
    if (change.op === "add") {
      added.push(change.to_activity!);
      continue;
    }
    flush();
    lastStep = change.from_step!;
    if (change.op === "replace") {
      sentences.push(`replaces step ${count(lastStep)}, ${change.from_activity}, with ${change.to_activity}`);
    } else if (change.op === "remove") {
      sentences.push(`removes step ${count(lastStep)}, ${change.from_activity}`);
    }
  }
  flush();
  return sentences;
}
