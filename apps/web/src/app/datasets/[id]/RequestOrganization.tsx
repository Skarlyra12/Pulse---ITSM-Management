"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import type { OrganizationJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { analysisHref, DEMO, organizationJobHref } from "@/lib/organization";

import ui from "../../ui.module.css";

export function RequestOrganization({ datasetId }: { datasetId: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<OrganizationJob>(`/api/v1/datasets/${datasetId}/organization`, { method: "POST" });
      router.push(
        job.status === "completed" && job.outcome_id ? analysisHref(job.outcome_id) : organizationJobHref(job.id),
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError(DEMO);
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
          aria-describedby={error ? "organization-error" : undefined}
          onClick={submit}
        >
          Analyse resources
        </button>
      </div>
      {error ? (
        <div id="organization-error" className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </div>
  );
}
