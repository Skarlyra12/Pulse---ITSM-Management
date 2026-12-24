import Link from "next/link";

import type { ConformanceResult } from "@/lib/api";
import { activitiesHref, casesHref } from "@/lib/conformance";
import { count, counted } from "@/lib/format";

import ui from "../../app/ui.module.css";
import { CasesLink } from "./VerdictSummary";
import styles from "./conformance.module.css";

/** What the check did not look at: only the lines that apply, and no section when none does. */
export function NotAssessed({ result }: { result: ConformanceResult }) {
  const without = result.cases_without_steps;
  // The difference of two stored numbers: the events that are not completed activities.
  const others = result.events - result.steps;
  const inCases = result.cases_with_other_events;
  const notInModel = result.activities_not_in_model;
  const notInLog = result.activities_not_in_log;
  if (without === 0 && others === 0 && notInModel === 0 && notInLog === 0) return null;
  return (
    <section className={ui.section} aria-labelledby="not-assessed-title">
      <div className={ui.sectionHead}>
        <h2 id="not-assessed-title">What is not assessed</h2>
      </div>
      <ul className={styles.lines}>
        {without > 0 ? (
          <li>
            <CasesLink
              href={casesHref(result.id, { verdict: "without_steps" })}
              value={without}
              label="without a completed activity"
            />{" "}
            {without === 1 ? "case has" : "cases have"} no completed activity
          </li>
        ) : null}
        {others > 0 ? (
          <li>
            {counted(others, "event")} {others === 1 ? "is not a step" : "are not steps"}:{" "}
            {result.other_events.map((item) => `${count(item.events)} ${item.lifecycle}`).join(", ")}, in{" "}
            <Link href={casesHref(result.id, { with_other_events: true })}>{counted(inCases, "case")}</Link>
          </li>
        ) : null}
        {notInModel > 0 ? (
          <li>
            The model does not name{" "}
            <Link href={activitiesHref(result.id, { in_model: false })}>
              {counted(notInModel, "activity", "activities")}
            </Link>{" "}
            of the log
          </li>
        ) : null}
        {notInLog > 0 ? (
          <li>
            The log never has{" "}
            <Link href={activitiesHref(result.id, { in_log: false })}>
              {counted(notInLog, "activity", "activities")}
            </Link>{" "}
            of the model
          </li>
        ) : null}
      </ul>
    </section>
  );
}
