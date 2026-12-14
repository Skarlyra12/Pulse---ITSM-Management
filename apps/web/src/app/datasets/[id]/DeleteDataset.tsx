"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiProblem, callApi } from "@/lib/client";
import { count } from "@/lib/format";

import ui from "../../ui.module.css";

/** Deletion asks for confirmation in the page, never with a browser dialog. */
export function DeleteDataset({ id, name, events }: { id: string; name: string; events: number }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await callApi<void>(`/api/v1/datasets/${id}`, { method: "DELETE" });
      router.push("/");
      router.refresh();
    } catch (problem) {
      setError(problem instanceof ApiProblem ? problem.message : "The dataset was not deleted.");
      setBusy(false);
    }
  }

  if (!confirming) {
    return (
      <div className={ui.actions}>
        <button type="button" className={ui.buttonDanger} onClick={() => setConfirming(true)}>
          Delete dataset
        </button>
        <span className={ui.meta}>Removes the dataset and all its events</span>
      </div>
    );
  }
  return (
    <div className={ui.confirm} role="group" aria-label="Confirm deletion">
      <p>
        Delete <strong>{name}</strong> and its {count(events)} events? This cannot be undone. The
        import report stays available.
      </p>
      {error ? <p className={ui.meta}>{error}</p> : null}
      <div className={ui.actions}>
        <button type="button" className={ui.buttonDanger} disabled={busy} onClick={remove}>
          {busy ? "Deleting…" : "Delete permanently"}
        </button>
        <button type="button" className={ui.button} onClick={() => setConfirming(false)}>
          Keep dataset
        </button>
      </div>
    </div>
  );
}
