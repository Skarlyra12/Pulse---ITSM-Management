"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import type { VariantJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { NO_FILTER, toFilterInput } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { type FilterDraft, FilterFields, fields, readDraft, TIMES_HINT } from "./FilterForm";
import styles from "./variants.module.css";

type Side = "a" | "b";
type Errors = ReturnType<typeof readDraft>["errors"];

/** The two filters of a comparison, with the controls of the ranking's filter. */
export function ComparisonForm({
  groupingId,
  activities,
  activitiesFailed,
}: {
  groupingId: string;
  /** Activities that have a step. */
  activities: string[];
  activitiesFailed: boolean;
}) {
  const id = useId();
  const router = useRouter();
  const [drafts, setDrafts] = useState<Record<Side, FilterDraft>>({
    a: fields(NO_FILTER),
    b: fields(NO_FILTER),
  });
  const [errors, setErrors] = useState<Record<Side, Errors>>({ a: {}, b: {} });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const a = readDraft(drafts.a);
    const b = readDraft(drafts.b);
    setErrors({ a: a.errors, b: b.errors });
    setError(null);
    if (!a.filter || !b.filter) return;
    setBusy(true);
    try {
      const job = await callApi<VariantJob>(`/api/v1/variant-groupings/${groupingId}/comparisons`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ a: toFilterInput(a.filter), b: toFilterInput(b.filter) }),
      });
      router.push(
        job.status === "completed" && job.outcome_id
          ? `/variant-comparisons/${job.outcome_id}`
          : `/variant-jobs/${job.id}`,
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError("This demo shows prepared results only");
      else setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <form className={ui.form} onSubmit={submit} aria-label="Compare two filters" noValidate>
      <p id={`${id}-hint`} className={ui.hint}>
        {TIMES_HINT}
      </p>
      <div className={styles.sides}>
        {(["a", "b"] as const).map((side) => (
          <fieldset key={side} className={`${ui.fieldset} ${styles.side}`}>
            <legend className={styles.sideName}>{side.toUpperCase()}</legend>
            <FilterFields
              draft={drafts[side]}
              onChange={(next) => setDrafts((previous) => ({ ...previous, [side]: next }))}
              errors={errors[side]}
              hintId={`${id}-hint`}
              activities={activities}
              activitiesFailed={activitiesFailed}
            />
          </fieldset>
        ))}
      </div>
      <div className={ui.actions}>
        <button
          type="submit"
          className={ui.buttonPrimary}
          disabled={busy}
          aria-describedby={error ? `${id}-refused` : undefined}
        >
          Compare
        </button>
      </div>
      {error ? (
        <div id={`${id}-refused`} className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </form>
  );
}
