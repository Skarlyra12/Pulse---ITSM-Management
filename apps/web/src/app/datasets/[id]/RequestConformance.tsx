"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { ConformanceJob, ReferenceModelPage, ReferenceModelSummary } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { resultHref } from "@/lib/conformance";

import ui from "../../ui.module.css";

const MODELS_PAGE = 100;

/**
 * A choice of the imported models and the button that checks this dataset against it. The first
 * page of models comes with the page (`null`: it did not load); more are asked for on request.
 */
export function RequestConformance({ datasetId, models }: { datasetId: string; models: ReferenceModelPage | null }) {
  const router = useRouter();
  const [items, setItems] = useState<ReferenceModelSummary[]>(models?.items ?? []);
  const [next, setNext] = useState(models?.next_cursor ?? null);
  const [chosen, setChosen] = useState(models?.items[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [moreError, setMoreError] = useState<string | null>(null);

  const [loading, setLoading] = useState(false);
  // The ref refuses a second press that arrives before the page is drawn again.
  const asking = useRef(false);
  const choice = useRef<HTMLSelectElement>(null);

  async function more() {
    if (asking.current) return;
    asking.current = true;
    setLoading(true);
    setMoreError(null);
    try {
      const params = new URLSearchParams({ limit: String(MODELS_PAGE), cursor: next! });
      const page = await callApi<ReferenceModelPage>(`/api/v1/reference-models?${params}`);
      setItems((previous) => [...previous, ...page.items]);
      setNext(page.next_cursor);
      // The button may leave with the last page: focus goes to the list it filled.
      choice.current?.focus();
    } catch (problem) {
      setMoreError(problem instanceof ApiProblem ? problem.message : "More models could not be loaded.");
    }
    asking.current = false;
    setLoading(false);
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<ConformanceJob>(`/api/v1/datasets/${datasetId}/conformance`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ model_id: chosen }),
      });
      router.push(
        job.status === "completed" && job.outcome_id ? resultHref(job.outcome_id) : `/conformance-jobs/${job.id}`,
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError("This demo shows prepared results only");
      else setError(problem.message);
      setBusy(false);
    }
  }

  const link = <Link href="/reference-models">Reference models</Link>;
  if (models === null) {
    return (
      <div className={ui.form}>
        <p className={ui.summary}>Reference models cannot be listed while the API is unavailable</p>
        <p>{link}</p>
      </div>
    );
  }
  if (items.length === 0) {
    return (
      <p>
        <Link href="/reference-models">Import a reference model first</Link>
      </p>
    );
  }
  return (
    <div className={ui.form}>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="conformance-model">
          Reference model
        </label>
        <select
          ref={choice}
          id="conformance-model"
          className={ui.select}
          value={chosen}
          onChange={(event) => setChosen(event.target.value)}
        >
          {items.map((model) => (
            <option key={model.id} value={model.id}>
              {model.name}
            </option>
          ))}
        </select>
      </div>
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.buttonPrimary}
          disabled={busy}
          aria-describedby={error ? "conformance-error" : undefined}
          onClick={submit}
        >
          Check against this model
        </button>
        {next ? (
          <button type="button" className={ui.button} aria-disabled={loading} onClick={more}>
            Load more models
          </button>
        ) : null}
        {link}
      </div>
      {moreError ? (
        <div className={ui.notice} role="alert">
          <p>{moreError}</p>
        </div>
      ) : null}
      {error ? (
        <div id="conformance-error" className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </div>
  );
}
