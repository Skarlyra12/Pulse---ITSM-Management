import Link from "next/link";

import type { ConformanceResult, Schemas } from "@/lib/api";
import { casesHref, formsHref } from "@/lib/conformance";
import { count, counted } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

type Line = {
  key: string;
  left: Schemas["Count"];
  narrow: Record<string, string>;
  /** Forms left without a verdict, or deviating forms left without their deviations. */
  deviating: boolean;
  why: string;
};

/** One sentence for each budget and scope that left something out. */
export function LimitsReached({ result }: { result: ConformanceResult }) {
  const { id, budgets } = result;
  const { check, alignment } = budgets;
  const before = (forms: number) => (forms === 1 ? "it" : "them");
  const all: Line[] = [
    {
      key: "check-form",
      left: check.left_out_form,
      narrow: { reason: "limit", limit_scope: "form" },
      deviating: false,
      why: `the check of each needs more than the limit of ${count(check.per_form)} pairs.`,
    },
    {
      key: "check-result",
      left: check.left_out_result,
      narrow: { reason: "limit", limit_scope: "result" },
      deviating: false,
      why:
        `the limit for all checks of this result (${count(check.per_result)} pairs) was used up ` +
        `before ${before(check.left_out_result.forms)}.`,
    },
    {
      key: "alignment-form",
      left: alignment.left_out_form,
      narrow: { not_listed: "form" },
      deviating: true,
      why: `each is larger than the limit for one explanation (${count(alignment.per_form)}).`,
    },
    {
      key: "alignment-result",
      left: alignment.left_out_result,
      narrow: { not_listed: "result" },
      deviating: true,
      why:
        `the limit for all explanations of this result (${count(alignment.per_result)}) was used up ` +
        `before ${before(alignment.left_out_result.forms)}.`,
    },
  ];
  const lines = all.filter((line) => line.left.forms > 0 || line.left.cases > 0);
  if (lines.length === 0) return null;
  return (
    <section className={ui.section} aria-labelledby="limits-title">
      <div className={ui.sectionHead}>
        <h2 id="limits-title">Limits that were reached</h2>
      </div>
      <ul className={styles.lines} role="list">
        {lines.map(({ key, left, narrow, deviating, why }) => {
          const one = left.forms === 1;
          return (
            <li key={key}>
              <Link href={formsHref(id, narrow)}>{counted(left.forms, deviating ? "deviating form" : "form")}</Link>,
              with <Link href={casesHref(id, narrow)}>{counted(left.cases, "case")}</Link>,{" "}
              {deviating ? (one ? "has" : "have") + " no listed deviations" : (one ? "was" : "were") + " not checked"}:{" "}
              {why}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
