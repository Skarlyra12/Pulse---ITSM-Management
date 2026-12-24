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
  // The list of what was not listed is per scope: one scope must hold the whole number.
  const scope =
    budgets.alignment.left_out_form.cases === notListed
      ? "form"
      : budgets.alignment.left_out_result.cases === notListed
        ? "result"
        : null;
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
          <p>Alignment fitness has no figure.</p>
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
          {scope === null ? (
            count(notListed)
          ) : (
            <CasesLink
              href={casesHref(id, { not_listed: scope })}
              value={notListed}
              label="deviating cases that are not counted"
            />
          )}{" "}
          deviating {notListed === 1 ? "case is not counted: its" : "cases are not counted: their"} deviations are not
          listed.
        </p>
      ) : null}
    </div>
  );
}
