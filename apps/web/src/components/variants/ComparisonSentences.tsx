import Link from "next/link";
import type { ReactNode } from "react";

import type { VariantComparison } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { type Change, classParams, type ClassChoice, mayReadAsChange } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import styles from "./variants.module.css";

export function classTotals(comparison: VariantComparison, change: Change) {
  return (
    comparison.classes.find((item) => item.change === change) ?? { variants: 0, a_cases: 0, b_cases: 0 }
  );
}

/** The table of a comparison, narrowed to a class. */
export function classHref(comparisonId: string, choice: ClassChoice): string {
  const query = classParams(choice).toString();
  return `/variant-comparisons/${comparisonId}${query ? `?${query}` : ""}#variants`;
}

/**
 * The answer of a comparison. A variant that is undetermined, not checked or unsure is
 * never counted or worded as new or disappeared, and while there is one, or the side has a
 * case that may have run another way, "none" is only "none can be called" (ADR-0041).
 */
export function ComparisonSentences({ comparison }: { comparison: VariantComparison }) {
  const { id, totals_a: a, totals_b: b, common_unsure: unsure } = comparison;
  const change = mayReadAsChange(comparison);
  const common = classTotals(comparison, "common");
  const onlyA = classTotals(comparison, "only_in_a");
  const onlyB = classTotals(comparison, "only_in_b");
  const undetermined = classTotals(comparison, "undetermined");
  const unchecked = classTotals(comparison, "not_checked");
  const certain = common.variants - unsure.variants;
  const open = undetermined.variants + unchecked.variants + unsure.variants > 0;

  if (a.selected === 0 && b.selected === 0) {
    return <p className={ui.summary}>Neither A nor B selects a case, so there is nothing to compare.</p>;
  }

  const link = (choice: ClassChoice, text: ReactNode) => <Link href={classHref(id, choice)}>{text}</Link>;

  // An order-dependent case inside a certain common variant, or a borderline case, may have run
  // another way. A side with either can hold a variant that no row shows as only its own.
  const mayHide = (totals: typeof a) => totals.order_dependent + totals.borderline > 0;

  /** "2 variants, with 3 cases, are new." */
  const oneSided = (kind: "only_in_a" | "only_in_b", variants: number, cases: number) => {
    const side = kind === "only_in_a" ? "A" : "B";
    if (variants === 0) {
      const soft = open || mayHide(kind === "only_in_a" ? a : b);
      if (!change) return soft ? `No variant can be called only in ${side}.` : `No variant is only in ${side}.`;
      if (kind === "only_in_b") return soft ? "No variant can be called new." : "No variant is new.";
      return soft ? "No variant can be said to have disappeared." : "No variant disappeared.";
    }
    const one = variants === 1;
    const verb = !change
      ? `${one ? "is" : "are"} only in ${side}`
      : kind === "only_in_b"
        ? `${one ? "is" : "are"} new`
        : "disappeared";
    return (
      <>
        {link({ change: kind }, counted(variants, "variant"))}, with{" "}
        {link({ change: kind }, counted(cases, "case"))}, {verb}.
      </>
    );
  };

  const cannot = (variants: number) =>
    `${variants === 1 ? "it" : "they"} cannot be called ${change ? "new or disappeared" : "only in A or only in B"}`;
  // "More" only where a variant was counted in an earlier sentence.
  const before = onlyB.variants + onlyA.variants + common.variants;
  const some = (variants: number, earlier: number) =>
    earlier > 0 ? `${count(variants)} more` : counted(variants, "variant");
  const empty = a.selected === 0 ? "A" : b.selected === 0 ? "B" : null;

  return (
    <div className={styles.answer}>
      <p>{oneSided("only_in_b", onlyB.variants, onlyB.b_cases)}</p>
      <p>{oneSided("only_in_a", onlyA.variants, onlyA.a_cases)}</p>
      {certain > 0 ? (
        <p>
          {link({ change: "common", unsure: false }, counted(certain, "variant"))}{" "}
          {certain === 1 ? "occurs" : "occur"} in both.
        </p>
      ) : unsure.variants === 0 ? (
        <p>No variant is recorded in both.</p>
      ) : null}
      {unsure.variants > 0 ? (
        <p>
          {link(
            { unsure: true },
            certain > 0 ? `${count(unsure.variants)} more` : counted(unsure.variants, "variant"),
          )}{" "}
          {unsure.variants === 1 ? "was" : "were"} recorded in both, with{" "}
          {link({ unsure: true }, counted(unsure.a_cases, "case"))} in A and{" "}
          {link({ unsure: true }, counted(unsure.b_cases, "case"))} in B, but another order of simultaneous
          events could put {unsure.variants === 1 ? "it" : "them"} on one side only.
        </p>
      ) : null}
      {undetermined.variants > 0 ? (
        <p>
          For {link({ change: "undetermined" }, some(undetermined.variants, before))}, with{" "}
          {link({ change: "undetermined" }, counted(undetermined.a_cases + undetermined.b_cases, "case"))},
          the order of events at one instant is not recorded, so {cannot(undetermined.variants)}.
        </p>
      ) : null}
      {unchecked.variants > 0 ? (
        <p>
          {link({ change: "not_checked" }, some(unchecked.variants, before + undetermined.variants))}, with{" "}
          {link({ change: "not_checked" }, counted(unchecked.a_cases + unchecked.b_cases, "case"))},{" "}
          {unchecked.variants === 1 ? "was" : "were"} not checked, so {cannot(unchecked.variants)}.
        </p>
      ) : null}
      {empty ? (
        <p className={ui.body}>
          {empty} selects no case, so nothing here is called new or disappeared.
        </p>
      ) : !change ? (
        <p className={ui.body}>
          Nothing here is called new or disappeared. That needs two periods, A ending no later than B begins,
          with the same first and last steps.
        </p>
      ) : null}
    </div>
  );
}
