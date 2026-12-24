import Link from "next/link";

import type { ConformanceResult } from "@/lib/api";
import { casesHref, WHAT_A_VERDICT_SAYS } from "@/lib/conformance";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** A number of cases as a link to exactly that list. */
export function CasesLink({ href, value, label }: { href: string; value: number; label: string }) {
  return (
    <Link href={href} aria-label={`${count(value)} ${label}`}>
      {count(value)}
    </Link>
  );
}

/** The sentence under every verdict (owner, G1). */
export function WhatAVerdictSays() {
  return <p className={ui.body}>{WHAT_A_VERDICT_SAYS}</p>;
}

/**
 * The three verdicts always together, zero counts included, with every denominator. No list
 * holds the cases with a completed activity alone, so that number is a link only where it is
 * the length of the list of all cases.
 */
export function VerdictSummary({ result }: { result: ConformanceResult }) {
  const { id, cases, cases_with_steps: withSteps, cases_without_steps: without, verdicts } = result;
  const { conforming, deviating, undetermined } = verdicts;
  const limited = undetermined.limit_form.cases + undetermined.limit_result.cases;
  const steps = (label: string) =>
    without === 0 ? (
      <CasesLink href={casesHref(id)} value={withSteps} label={label} />
    ) : (
      count(withSteps)
    );
  return (
    <>
      <p className={styles.answer}>
        <span>
          Of <CasesLink href={casesHref(id)} value={cases} label={cases === 1 ? "case in all" : "cases in all"} />{" "}
          {cases === 1 ? "case" : "cases"}, {steps("with a completed activity")}{" "}
          {withSteps === 1 ? "has" : "have"} a completed activity and{" "}
          <CasesLink href={casesHref(id, { verdict: "without_steps" })} value={without} label="without one" />{" "}
          {without === 1 ? "has" : "have"} none. Of those {steps("with a completed activity, again")}:{" "}
          <CasesLink href={casesHref(id, { verdict: "conforming" })} value={conforming.cases} label="conforming" />{" "}
          {conforming.cases === 1 ? "conforms" : "conform"}.{" "}
          <CasesLink href={casesHref(id, { verdict: "deviating" })} value={deviating.cases} label="deviating" />{" "}
          {deviating.cases === 1 ? "deviates" : "deviate"}:{" "}
          <CasesLink
            href={casesHref(id, { verdict: "deviating", may_be_incomplete: true })}
            value={deviating.may_be_incomplete.cases}
            label="that may be incomplete"
          />{" "}
          may be incomplete,{" "}
          <CasesLink
            href={casesHref(id, { verdict: "deviating", may_be_incomplete: false })}
            value={deviating.cannot_be_completed.cases}
            label="that cannot be completed"
          />{" "}
          cannot be completed.{" "}
          <CasesLink
            href={casesHref(id, { verdict: "undetermined" })}
            value={undetermined.cases}
            label="undetermined"
          />{" "}
          {undetermined.cases === 1 ? "is" : "are"} undetermined:{" "}
          <CasesLink
            href={casesHref(id, { verdict: "undetermined", reason: "order" })}
            value={undetermined.order.cases}
            label="because an order is not recorded"
          />{" "}
          because an order is not recorded,{" "}
          <CasesLink
            href={casesHref(id, { verdict: "undetermined", reason: "limit" })}
            value={limited}
            label="because a limit was reached"
          />{" "}
          because a limit was reached.
        </span>
      </p>
      <WhatAVerdictSays />
    </>
  );
}
