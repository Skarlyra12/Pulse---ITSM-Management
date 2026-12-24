"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiProblem, callApi } from "@/lib/client";
import { inUseWords } from "@/lib/conformance";
import type { ReferenceModel } from "@/lib/api";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** Deletion asks for confirmation in the page. A model that something names has no button. */
export function DeleteModel({ model }: { model: ReferenceModel }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await callApi<void>(`/api/v1/reference-models/${model.id}`, { method: "DELETE" });
      router.push("/reference-models");
      router.refresh();
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The model was not deleted.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError("This demo shows prepared results only");
      else {
        setError(problem.message);
        // A result or a job may have appeared since the page was read.
        if (problem.status === 409) router.refresh();
      }
      setBusy(false);
    }
  }

  if (!model.deletable) {
    return (
      <>
        {inUseWords(model).map((sentence) => (
          <p key={sentence} className={ui.body}>
            {sentence}
          </p>
        ))}
      </>
    );
  }
  const failure = error ? (
    <div id="delete-model-error" className={ui.notice} role="alert">
      <p>{error}</p>
    </div>
  ) : null;
  if (!confirming) {
    return (
      <div className={ui.actions}>
        <button type="button" className={ui.buttonDanger} onClick={() => setConfirming(true)}>
          Delete model
        </button>
      </div>
    );
  }
  return (
    <div className={ui.confirm} role="group" aria-label="Confirm deletion">
      <p className={styles.name}>
        Delete <strong>{model.name}</strong>? This cannot be undone.
      </p>
      {failure}
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.buttonDanger}
          disabled={busy}
          aria-describedby={error ? "delete-model-error" : undefined}
          onClick={remove}
        >
          {busy ? "Deleting…" : "Delete permanently"}
        </button>
        <button type="button" className={ui.button} onClick={() => setConfirming(false)}>
          Keep model
        </button>
      </div>
    </div>
  );
}
