"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import type { ConformanceForm } from "@/lib/api";
import { casesHref, formHref, STEPS_AT_ONE_INSTANT, verdictLabel } from "@/lib/conformance";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import { firstInstants, FormLine } from "./FormLine";
import styles from "./conformance.module.css";

const PAGE_SIZE = 50;
const SHOWN_STEPS = 12;

/** The forms of a result in the order of the API. Give it `key={path}`. */
export function FormsTable({ resultId, path }: { resultId: string; path: string }) {
  const page = usePaged<ConformanceForm>(path, PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The forms" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.some((form) => form.instants.some((size) => size > 1)) ? (
        <p className={ui.meta}>{STEPS_AT_ONE_INSTANT}</p>
      ) : null}
      {page.items.length > 0 ? (
        <ScrollTable label="Form rows">
          <table className={`${ui.table} ${styles.rows}`} aria-busy={page.loading}>
            <thead>
              <tr>
                <th scope="col" className={ui.numeric}>
                  Form
                </th>
                <th scope="col">Steps</th>
                <th scope="col">Verdict</th>
                <th scope="col" className={ui.numeric}>
                  Cases
                </th>
                <th scope="col" className={ui.numeric}>
                  Deviations
                </th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((form) => {
                const groups = firstInstants(form.first_steps, form.instants, SHOWN_STEPS);
                const shown = groups.reduce((sum, group) => sum + group.length, 0);
                return (
                  <tr key={form.number}>
                    <th scope="row" className={ui.numeric}>
                      <span className={styles.label} aria-hidden="true">
                        Form
                      </span>
                      <Link href={formHref(resultId, form.number)}>{count(form.number)}</Link>
                    </th>
                    <td className={styles.formColumn}>
                      <FormLine
                        label={`Steps of form ${form.number}`}
                        groups={groups}
                        hidden={form.step_count - shown}
                        moreHref={formHref(resultId, form.number)}
                      />
                    </td>
                    <td>{verdictLabel(form)}</td>
                    <td className={ui.numeric}>
                      <span className={styles.label} aria-hidden="true">
                        Cases
                      </span>
                      <Link href={casesHref(resultId, { form: String(form.number) })}>{count(form.cases)}</Link>
                    </td>
                    <td className={ui.numeric}>
                      {form.verdict === "deviating" ? (
                        <span className={styles.label} aria-hidden="true">
                          Deviations
                        </span>
                      ) : null}
                      {form.cost !== null ? (
                        <Link href={`${formHref(resultId, form.number)}#alignment`}>{count(form.cost)}</Link>
                      ) : form.not_listed !== null ? (
                        // The column does not wrap figures; these words may.
                        <span className={ui.cellNote}>
                          not listed: limit for {form.not_listed === "form" ? "one explanation" : "all explanations"}
                        </span>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="forms"
      />
    </>
  );
}
