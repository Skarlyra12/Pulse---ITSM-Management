"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import type { DiscoveryJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";

import ui from "../../ui.module.css";

type Projection = "activity_lifecycle" | "activity";

export function RequestDiscovery({ datasetId }: { datasetId: string }) {
  const router = useRouter();
  const fieldId = useId();
  const [projection, setProjection] = useState<Projection>("activity_lifecycle");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<DiscoveryJob>(`/api/v1/datasets/${datasetId}/discoveries`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ algorithm: "dfg", projection }),
      });
      router.push(
        job.status === "completed" && job.model_id ? `/models/${job.model_id}` : `/discoveries/${job.id}`,
      );
    } catch (problem) {
      setError(problem instanceof ApiProblem ? problem.message : "The request could not be sent.");
      setBusy(false);
    }
  }

  return (
    <form className={ui.form} onSubmit={submit} style={{ marginTop: "var(--space-4)" }}>
      <div className={ui.field}>
        <label htmlFor={fieldId} className={ui.label}>
          Graph nodes
        </label>
        <select
          id={fieldId}
          className={ui.select}
          style={{ maxWidth: 440 }}
          value={projection}
          onChange={(event) => setProjection(event.target.value as Projection)}
        >
          <option value="activity_lifecycle">One per activity and lifecycle transition</option>
          <option value="activity">One per activity</option>
        </select>
        <p className={ui.hint}>
          With one node per activity, a start and a complete event of the same activity count as
          two occurrences of one node, and as a self-loop where one directly follows the other
        </p>
      </div>
      <div className={ui.actions}>
        <button type="submit" className={ui.buttonPrimary} disabled={busy}>
          Discover the directly-follows graph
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
