import type { ConformanceResult } from "@/lib/api";
import { casesHref, NO_FITNESS } from "@/lib/conformance";
import { count, counted } from "@/lib/format";

import { CasesLink } from "./VerdictSummary";
import styles from "./conformance.module.css";

/**
 * Case fitness over the decided cases, and the possible range over every case with a completed
 * activity: two statements, never one number (owner, G1). Alignment fitness is its own.
 */
export function Fitness({ result }: { result: ConformanceResult }) {
  const { id, case_fitness: cases, alignment_fitness: alignment, verdicts, budgets } = result;
  const unknown = verdicts.undetermined.cases;
  const notListed = alignment.left_out.not_listed;
  // The list of what was not listed is per scope: with both, each has its own number.
  const form = budgets.alignment.left_out_form.cases;
  const whole = budgets.alignment.left_out_result.cases;
  const both = form > 0 && whole > 0;
  return (
    <div className={styles.answer}>
      {cases.decided === 0 ? (
        <p>{NO_FITNESS}</p>
      ) : (
        <p>
          Case fitness:{" "}
          <CasesLink href={casesHref(id, { verdict: "conforming" })} value={cases.conforming} label="conforming" /> of{" "}
          {count(cases.decided)} decided {cases.decided === 1 ? "case" : "cases"}{" "}
          {cases.conforming === 1 ? "conforms" : "conform"}.
        </p>
      )}
      {cases.with_steps === 0 ? null : unknown === 0 ? (
        cases.decided === 0 ? null : (
          <p>No case is undetermined, so this is also the share of all cases with a completed activity.</p>
        )
      ) : (
        <p>
          Counting the{" "}
          <CasesLink href={casesHref(id, { verdict: "undetermined" })} value={unknown} label="undetermined cases" />{" "}
          undetermined {unknown === 1 ? "case" : "cases"} either way, between {count(cases.at_least)} and{" "}
          {count(cases.at_most)} of the {count(cases.with_steps)}{" "}
          {cases.with_steps === 1 ? "case" : "cases"} with a completed activity{" "}
          {cases.with_steps === 1 ? "conforms" : "conform"}.
        </p>
      )}
      {alignment.cases === 0 ? (
        cases.decided === 0 ? null : (
          <p>Alignment fitness has no figure: no case conforms, and the deviations of no deviating case are listed.</p>
        )
      ) : (
        <p>
          Alignment fitness: {counted(alignment.cost, "change")} of at most {count(alignment.worst)} over{" "}
          {alignment.cases === cases.decided ? "the same " : ""}
          {counted(alignment.cases, "case")}.
        </p>
      )}
      {notListed > 0 ? (
        <p>
          {both ? (
            count(notListed)
          ) : (
            <CasesLink
              href={casesHref(id, { not_listed: form > 0 ? "form" : "result" })}
              value={notListed}
              label="deviating cases that are not counted"
            />
          )}{" "}
          deviating {notListed === 1 ? "case is not counted: its" : "cases are not counted: their"} deviations are not
          listed
          {both ? (
            <>
              {" "}
              (
              <CasesLink href={casesHref(id, { not_listed: "form" })} value={form} label="for the limit of one explanation" />{" "}
              for the limit of one explanation,{" "}
              <CasesLink href={casesHref(id, { not_listed: "result" })} value={whole} label="for the limit of all explanations" />{" "}
              for the limit of all explanations)
            </>
          ) : null}
          .
        </p>
      ) : null}
    </div>
  );
}
