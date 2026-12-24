import Link from "next/link";

import type { ConformanceResult, Schemas } from "@/lib/api";
import { casesHref, formsHref } from "@/lib/conformance";
import { count, counted } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** One sentence for each budget and scope that left something out. */
export function LimitsReached({ result }: { result: ConformanceResult }) {
  const { id, budgets } = result;
  const { check, alignment } = budgets;
  const all: { key: string; left: Schemas["Count"]; narrow: Record<string, string>; sentence: string }[] = [
    {
      key: "check-form",
      left: check.left_out_form,
      narrow: { reason: "limit", limit_scope: "form" },
      sentence: `The check of this form's orders needs more than the limit of ${count(check.per_form)} pairs.`,
    },
    {
      key: "check-result",
      left: check.left_out_result,
      narrow: { reason: "limit", limit_scope: "result" },
      sentence: `The limit for all checks of this result (${count(check.per_result)} pairs) was used up before this form.`,
    },
    {
      key: "alignment-form",
      left: alignment.left_out_form,
      narrow: { not_listed: "form" },
      sentence:
        "Deviating. Its deviations are not listed: this form is larger than the limit for one explanation " +
        `(${count(alignment.per_form)}).`,
    },
    {
      key: "alignment-result",
      left: alignment.left_out_result,
      narrow: { not_listed: "result" },
      sentence:
        "Deviating. Its deviations are not listed: the limit for all explanations of this result " +
        `(${count(alignment.per_result)}) was used up.`,
    },
  ];
  const lines = all.filter((line) => line.left.forms > 0 || line.left.cases > 0);
  if (lines.length === 0) return null;
  return (
    <section className={ui.section} aria-labelledby="limits-title">
      <div className={ui.sectionHead}>
        <h2 id="limits-title">Limits that were reached</h2>
      </div>
      <ul className={styles.lines}>
        {lines.map((line) => (
          <li key={line.key}>
            <Link href={formsHref(id, line.narrow)}>{counted(line.left.forms, "form")}</Link>, with{" "}
            <Link href={casesHref(id, line.narrow)}>{counted(line.left.cases, "case")}</Link>: {line.sentence}
          </li>
        ))}
      </ul>
    </section>
  );
}
