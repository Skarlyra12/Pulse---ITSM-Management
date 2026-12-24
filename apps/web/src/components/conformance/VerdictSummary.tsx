import Link from "next/link";

import type { ConformanceResult } from "@/lib/api";
import { casesHref, WHAT_A_VERDICT_SAYS } from "@/lib/conformance";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** A number of cases as a link to exactly that list. Its name is the number: the sentence says of what. */
export function CasesLink({ href, value }: { href: string; value: number }) {
  return <Link href={href}>{count(value)}</Link>;
}

/** The sentence under every verdict (owner, G1). */
export function WhatAVerdictSays() {
  return <p className={ui.body}>{WHAT_A_VERDICT_SAYS}</p>;
}

/**
 * The three verdicts always together, zero counts included, with every denominator. No list
 * holds the cases with a completed activity alone, so that number is text.
 */
export function VerdictSummary({ result }: { result: ConformanceResult }) {
  const { id, cases, cases_with_steps: withSteps, cases_without_steps: without, verdicts } = result;
  const { conforming, deviating, undetermined } = verdicts;
  const limited = undetermined.limit_form.cases + undetermined.limit_result.cases;
  return (
    <>
      <p className={styles.answer}>
        <span>
          Of <CasesLink href={casesHref(id)} value={cases} /> {cases === 1 ? "case" : "cases"}, {count(withSteps)}{" "}
          {withSteps === 1 ? "has" : "have"} a completed activity and{" "}
          <CasesLink href={casesHref(id, { verdict: "without_steps" })} value={without} />{" "}
          {without === 1 ? "has" : "have"} none. Of those {count(withSteps)}:{" "}
          <CasesLink href={casesHref(id, { verdict: "conforming" })} value={conforming.cases} />{" "}
          {conforming.cases === 1 ? "conforms" : "conform"}.{" "}
          <CasesLink href={casesHref(id, { verdict: "deviating" })} value={deviating.cases} />{" "}
          {deviating.cases === 1 ? "deviates" : "deviate"}:{" "}
          <CasesLink
            href={casesHref(id, { verdict: "deviating", may_be_incomplete: true })}
            value={deviating.may_be_incomplete.cases}
          />{" "}
          may be incomplete,{" "}
          <CasesLink
            href={casesHref(id, { verdict: "deviating", may_be_incomplete: false })}
            value={deviating.cannot_be_completed.cases}
          />{" "}
          cannot be completed. <CasesLink href={casesHref(id, { verdict: "undetermined" })} value={undetermined.cases} />{" "}
          {undetermined.cases === 1 ? "is" : "are"} undetermined:{" "}
          <CasesLink
            href={casesHref(id, { verdict: "undetermined", reason: "order" })}
            value={undetermined.order.cases}
          />{" "}
          because an order is not recorded,{" "}
          <CasesLink href={casesHref(id, { verdict: "undetermined", reason: "limit" })} value={limited} /> because a
          limit was reached.
        </span>
      </p>
      <WhatAVerdictSays />
    </>
  );
}
