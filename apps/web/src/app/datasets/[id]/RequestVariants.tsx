"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import type { VariantJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";

import ui from "../../ui.module.css";

export function RequestVariants({ datasetId }: { datasetId: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<VariantJob>(`/api/v1/datasets/${datasetId}/variants`, { method: "POST" });
      router.push(
        job.status === "completed" && job.outcome_id ? `/variants/${job.outcome_id}` : `/variant-jobs/${job.id}`,
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError("This demo shows prepared results only");
      else setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <div className={ui.form}>
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.buttonPrimary}
          disabled={busy}
          aria-describedby={error ? "variants-error" : undefined}
          onClick={submit}
        >
          Find variants
        </button>
      </div>
      {error ? (
        <div id="variants-error" className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </div>
  );
}
