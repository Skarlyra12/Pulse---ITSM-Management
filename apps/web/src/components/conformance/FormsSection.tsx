import Link from "next/link";

import type { ConformanceResult } from "@/lib/api";
import {
  activitiesHref,
  type AddressQuery,
  formsHref,
  readNarrow,
  resultHref,
  undescribed,
} from "@/lib/conformance";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import { FormsTable } from "./FormsTable";
import styles from "./conformance.module.css";

const NAMES = ["verdict", "reason", "limit_scope", "may_be_incomplete", "not_listed"] as const;

/** The links above the table: each with the number of forms that the result stores. */
function choices(result: ConformanceResult): [string, number, Record<string, string>][] {
  const { conforming, deviating, undetermined } = result.verdicts;
  return [
    ["All forms", result.forms, {}],
    ["Conforming", conforming.forms, { verdict: "conforming" }],
    ["Deviating", deviating.forms, { verdict: "deviating" }],
    [
      "Deviating, may be incomplete",
      deviating.may_be_incomplete.forms,
      { verdict: "deviating", may_be_incomplete: "true" },
    ],
    [
      "Deviating, cannot be completed",
      deviating.cannot_be_completed.forms,
      { verdict: "deviating", may_be_incomplete: "false" },
    ],
    ["Undetermined", undetermined.forms, { verdict: "undetermined" }],
    ["Undetermined, order not recorded", undetermined.order.forms, { verdict: "undetermined", reason: "order" }],
    // Both scopes together: the list by the reason has their length.
    [
      "Undetermined, not checked",
      undetermined.limit_form.forms + undetermined.limit_result.forms,
      { verdict: "undetermined", reason: "limit" },
    ],
  ];
}

const same = (a: Record<string, string>, b: Record<string, string>) =>
  Object.keys(a).length === Object.keys(b).length && Object.entries(a).every(([name, value]) => b[name] === value);

export function FormsSection({ result, query }: { result: ConformanceResult; query: AddressQuery }) {
  const { narrow, unreadable: unread } = readNarrow(query, NAMES);
  // No form is without a step, and a combination that no words describe names no list.
  const unreadable =
    unread.length > 0 ? unread : narrow.verdict === "without_steps" ? ["verdict"] : undescribed(narrow);
  const readable = unreadable.length === 0;
  const params = new URLSearchParams(narrow).toString();
  const path = `/api/v1/conformance-results/${result.id}/forms${params ? `?${params}` : ""}`;
  return (
    <section className={ui.section} aria-labelledby="forms">
      <div className={ui.sectionHead}>
        <h2 id="forms">Forms</h2>
        <Link href={activitiesHref(result.id)}>Deviations by activity</Link>
      </div>
      <ul className={styles.narrow} role="list" aria-label="Narrow the forms">
        {choices(result).map(([words, forms, chosen]) => (
          <li key={words}>
            <Link
              href={Object.keys(chosen).length ? formsHref(result.id, chosen) : `${resultHref(result.id)}#forms`}
              aria-current={readable && same(chosen, narrow) ? "page" : undefined}
            >
              {words}: {count(forms)}
            </Link>
          </li>
        ))}
      </ul>
      {readable && narrow.limit_scope ? (
        <p>Undetermined forms: not checked, limit for {narrow.limit_scope === "form" ? "one form" : "all checks"}</p>
      ) : null}
      {readable && narrow.not_listed ? (
        <p>
          Deviating forms whose deviations are not listed: limit for{" "}
          {narrow.not_listed === "form" ? "one explanation" : "all explanations"}
        </p>
      ) : null}
      {readable ? (
        <FormsTable key={path} resultId={result.id} path={path} />
      ) : (
        <div className={ui.notice} role="alert">
          <p>This address cannot be read. Correct {unreadable.join(" and ")}</p>
        </div>
      )}
    </section>
  );
}
