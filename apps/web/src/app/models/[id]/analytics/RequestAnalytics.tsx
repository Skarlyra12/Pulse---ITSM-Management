"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import styles from "@/components/analytics/analytics.module.css";
import type { AnalyticsJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { counted } from "@/lib/format";

import ui from "../../../ui.module.css";

type Choice = { name: string; cases: number };

function Choices({
  legend,
  hint,
  choices,
  chosen,
  onChange,
  noun,
}: {
  legend: string;
  hint: string;
  choices: Choice[];
  chosen: Set<string>;
  onChange: (next: Set<string>) => void;
  noun: string;
}) {
  return (
    <fieldset className={ui.fieldset}>
      <legend>{legend}</legend>
      <p className={`${ui.hint} ${styles.measure}`}>{hint}</p>
      {choices.length === 0 ? (
        <p className={ui.meta}>No activity {noun} a case in this model</p>
      ) : (
        <ul className={styles.checklist}>
          {choices.map((choice) => (
            <li key={choice.name}>
              <label>
                <input
                  type="checkbox"
                  checked={chosen.has(choice.name)}
                  onChange={(event) => {
                    const next = new Set(chosen);
                    if (event.target.checked) next.add(choice.name);
                    else next.delete(choice.name);
                    onChange(next);
                  }}
                />
                <span>
                  {choice.name} <span className={ui.meta}>{noun} {counted(choice.cases, "case")}</span>
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}

/** Declares the completion policy and the pairing rule, then requests the computation. */
export function RequestAnalytics({ modelId, ends, starts }: { modelId: string; ends: Choice[]; starts: Choice[] }) {
  const router = useRouter();
  const [end, setEnd] = useState<Set<string>>(new Set());
  const [start, setStart] = useState<Set<string>>(new Set());
  const [resources, setResources] = useState<"disambiguate" | "ignore">("disambiguate");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<AnalyticsJob>(`/api/v1/models/${modelId}/analytics`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          end_activities: [...end],
          start_activities: end.size ? [...start] : [],
          resources,
        }),
      });
      router.push(job.status === "completed" && job.result_id ? `/analytics/${job.result_id}` : `/analytics-jobs/${job.id}`);
    } catch (problem) {
      setError(problem instanceof ApiProblem ? problem.message : "The request could not be sent.");
      setBusy(false);
    }
  }

  return (
    <form className={ui.form} onSubmit={submit}>
      <Choices
        legend="End activities"
        hint="A case is complete when its last event is a finished execution of one of these. Without any, no case is known to be complete, and only observed spans are measured, never throughput."
        choices={ends}
        chosen={end}
        onChange={setEnd}
        noun="ends"
      />
      {end.size ? (
        <Choices
          legend="Start activities (optional)"
          hint="A complete case must also begin with one of these. A case that does not may have started before the log did."
          choices={starts}
          chosen={start}
          onChange={setStart}
          noun="starts"
        />
      ) : null}
      <fieldset className={ui.fieldset}>
        <legend>Pairing start and complete events</legend>
        <ul className={styles.checklist}>
          <li>
            <label>
              <input
                type="radio"
                name="resources"
                checked={resources === "disambiguate"}
                onChange={() => setResources("disambiguate")}
              />
              <span>
                Use resources: they separate overlapping executions, and a start and a complete by
                different resources are not paired
              </span>
            </label>
          </li>
          <li>
            <label>
              <input
                type="radio"
                name="resources"
                checked={resources === "ignore"}
                onChange={() => setResources("ignore")}
              />
              <span>Ignore resources: overlapping executions stay unpaired, hand-overs pair</span>
            </label>
          </li>
        </ul>
      </fieldset>
      <div className={ui.actions}>
        <button type="submit" className={ui.buttonPrimary} disabled={busy}>
          Compute analytics
        </button>
      </div>
      {error ? (
        <div className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </form>
  );
}
