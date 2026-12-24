import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { FormAlignment } from "@/components/conformance/FormAlignment";
import { FormSteps } from "@/components/conformance/FormSteps";
import { ResultHead } from "@/components/conformance/ResultHead";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ConformanceForm, type ConformanceResult } from "@/lib/api";
import { casesHref, notListedSentence, resultHref, verdictLabel, verdictSentences } from "@/lib/conformance";
import { count } from "@/lib/format";

import ui from "../../../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Form" };

export default async function FormPage({ params }: { params: Promise<{ id: string; number: string }> }) {
  const { id, number } = await params;
  const base = `/api/v1/conformance-results/${encodeURIComponent(id)}`;
  const formPath = `${base}/forms/${encodeURIComponent(number)}`;
  const [result, found] = await Promise.all([apiGet<ConformanceResult>(base), apiGet<ConformanceForm>(formPath)]);
  if (result.kind === "not_found" || found.kind === "not_found") notFound();
  if (result.kind === "unreachable" || found.kind === "unreachable") {
    return <p className={ui.summary}>The form cannot be shown while the API is unavailable</p>;
  }
  const form = found.data;
  const { budgets } = result.data;
  return (
    <div className={ui.stack}>
      <ResultHead
        result={result.data}
        title={`Form ${count(form.number)}`}
        back={`${resultHref(result.data.id)}#forms`}
        backWords="Back to the result"
      >
        <div className={styles.answer}>
          <p>{verdictLabel(form)}</p>
          {verdictSentences(form, budgets.check).map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
          <p>
            <Link href={casesHref(result.data.id, { form: String(form.number) })}>{count(form.cases)}</Link>{" "}
            {form.cases === 1 ? "case has" : "cases have"} this form.
          </p>
          {form.order_dependent && form.pairs !== null ? (
            <p>
              This form has several possible orders. The check counted {count(form.pairs)}{" "}
              {form.pairs === 1 ? "pair" : "pairs"}.
            </p>
          ) : null}
        </div>
      </ResultHead>

      <section className={ui.section} aria-labelledby="steps-title">
        <div className={ui.sectionHead}>
          <h2 id="steps-title">Steps</h2>
        </div>
        <FormSteps path={`${formPath}/steps`} number={form.number} instants={form.instants} />
      </section>

      {form.verdict === "deviating" ? (
        <section className={ui.section} aria-labelledby="alignment">
          <div className={ui.sectionHead}>
            <h2 id="alignment">Alignment</h2>
          </div>
          {form.cost !== null ? (
            <>
              <p className={styles.answer}>
                At least {count(form.cost)} {form.cost === 1 ? "change separates" : "changes separate"} these cases from
                the model.
              </p>
              <FormAlignment
                path={`${formPath}/alignment`}
                number={form.number}
                shared={form.instants.some((size) => size > 1)}
              />
            </>
          ) : form.not_listed !== null ? (
            <p className={styles.figures}>{notListedSentence(form.not_listed, budgets.alignment)}</p>
          ) : null}
        </section>
      ) : null}
    </div>
  );
}
