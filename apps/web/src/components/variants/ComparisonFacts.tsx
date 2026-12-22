import Link from "next/link";

import { ScrollTable } from "@/components/ScrollTable";
import type { VariantComparison } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { comparisonCasesHref, mayReadAsChange, type Side } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { classTotals } from "./ComparisonSentences";
import styles from "./variants.module.css";

/** The cases of both sides, each number opening them. */
export function ComparisonTotals({ comparison }: { comparison: VariantComparison }) {
  const { id, totals_a: a, totals_b: b } = comparison;
  const cell = (value: number, side: Side, narrow: Record<string, string> = {}) => (
    <td className={ui.numeric}>
      <Link href={comparisonCasesHref(id, side, narrow)}>{count(value)}</Link>
    </td>
  );
  return (
    <ScrollTable label="Cases of both sides">
      <table className={`${ui.table} ${styles.totals}`}>
        <thead>
          <tr>
            <th scope="col">Cases</th>
            <th scope="col" className={ui.numeric}>
              A
            </th>
            <th scope="col" className={ui.numeric}>
              B
            </th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Selected</th>
            {cell(a.selected, "a")}
            {cell(b.selected, "b")}
          </tr>
          <tr>
            <th scope="row">Borderline</th>
            {cell(a.borderline, "borderline_a")}
            {cell(b.borderline, "borderline_b")}
          </tr>
          <tr>
            <th scope="row">Without a completed activity</th>
            {cell(a.without_steps, "without_steps_a")}
            {cell(b.without_steps, "without_steps_b")}
          </tr>
          <tr>
            <th scope="row">Order-dependent, of the selected</th>
            {cell(a.order_dependent, "a", { order_dependent: "true" })}
            {cell(b.order_dependent, "b", { order_dependent: "true" })}
          </tr>
          <tr>
            <th scope="row">Selected on both sides</th>
            <td className={ui.numeric} colSpan={2}>
              <Link href={comparisonCasesHref(id, "both")}>{count(comparison.both)}</Link>
            </td>
          </tr>
          <tr>
            <th scope="row">Selected on neither side</th>
            <td className={ui.numeric} colSpan={2}>
              <Link href={comparisonCasesHref(id, "neither")}>{count(comparison.neither)}</Link>
            </td>
          </tr>
        </tbody>
      </table>
    </ScrollTable>
  );
}

/** The limits of the answer: only the ones that apply to this comparison. */
export function ComparisonNotes({ comparison }: { comparison: VariantComparison }) {
  const { id, totals_a: a, totals_b: b } = comparison;
  const undetermined = classTotals(comparison, "undetermined").variants;
  const unchecked = classTotals(comparison, "not_checked").variants;
  const unfinished = mayReadAsChange(comparison) && !comparison.a.ends_with && !comparison.b.ends_with;
  const ordered = a.order_dependent + b.order_dependent > 0;
  if (!ordered && !undetermined && !unchecked && !comparison.limit_reached && !unfinished) return null;
  return (
    <section className={ui.section} aria-labelledby="notes-title">
      <div className={ui.sectionHead}>
        <h2 id="notes-title">Notes</h2>
      </div>
      <ul className={styles.lines}>
        {ordered ? (
          <li>
            The order of simultaneous events is not recorded. In any row, the number of cases of A can be
            wrong by at most{" "}
            <Link href={comparisonCasesHref(id, "a", { order_dependent: "true" })}>
              {count(a.order_dependent)}
            </Link>
            , and of B by at most{" "}
            <Link href={comparisonCasesHref(id, "b", { order_dependent: "true" })}>
              {count(b.order_dependent)}
            </Link>
            : the order-dependent cases of that side
          </li>
        ) : null}
        {undetermined > 0 ? (
          <li>
            A variant is undetermined when it is on one side only, and each of its cases could have run like
            a case of the other side if the events of one instant happened in another order
          </li>
        ) : null}
        {unchecked > 0 || comparison.limit_reached ? (
          <li>
            The limit of {counted(comparison.max_steps, "compared step")} was reached after{" "}
            {count(comparison.compared_steps)}.{" "}
            {unchecked > 0
              ? `${counted(unchecked, "variant")} ${unchecked === 1 ? "was" : "were"} not checked`
              : "Every variant was still decided"}
          </li>
        ) : null}
        {unfinished ? (
          <li>
            Cases of the later period that had not finished when the log was exported can look like new,
            shorter variants. To narrow this, compare again with a chosen last step
          </li>
        ) : null}
      </ul>
    </section>
  );
}
