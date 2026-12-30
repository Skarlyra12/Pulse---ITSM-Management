"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import type { SlaRule } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { DEMO, ruleInUse, rulesHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

/** Deletion asks for confirmation in the page. A rule that something names has no button. */
export function DeleteRule({ rule }: { rule: SlaRule }) {
  const router = useRouter();
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The pressed button leaves the page: focus goes to the one that takes its place.
  const opener = useRef<HTMLButtonElement>(null);
  const keeper = useRef<HTMLButtonElement>(null);
  const moved = useRef(false);

  useEffect(() => {
    if (moved.current) (confirming ? keeper : opener).current?.focus();
  }, [confirming]);

  function ask(open: boolean) {
    moved.current = true;
    setConfirming(open);
  }

  async function remove() {
    setBusy(true);
    setError(null);
    try {
      await callApi<void>(`/api/v1/sla-rules/${rule.id}`, { method: "DELETE" });
      router.push(rulesHref);
      router.refresh();
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The rule was not deleted.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError(DEMO);
      else {
        setError(problem.message);
        // A result or a job may have appeared since the page was read.
        if (problem.status === 409) router.refresh();
      }
      setBusy(false);
    }
  }

  if (!rule.deletable) {
    return (
      <>
        {ruleInUse(rule).map((sentence) => (
          <p key={sentence} className={ui.body}>
            {sentence}
          </p>
        ))}
      </>
    );
  }
  const failure = error ? (
    <div id="delete-rule-error" className={ui.notice} role="alert">
      <p>{error}</p>
    </div>
  ) : null;
  if (!confirming) {
    return (
      <div className={ui.actions}>
        <button ref={opener} type="button" className={ui.buttonDanger} onClick={() => ask(true)}>
          Delete rule
        </button>
      </div>
    );
  }
  return (
    <div className={ui.confirm} role="group" aria-label="Confirm deletion">
      <p className={styles.wrap}>
        Delete <strong>{rule.name}</strong>? This cannot be undone.
      </p>
      {failure}
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.buttonDanger}
          disabled={busy}
          aria-describedby={error ? "delete-rule-error" : undefined}
          onClick={remove}
        >
          {busy ? "Deleting…" : "Delete permanently"}
        </button>
        <button ref={keeper} type="button" className={ui.button} onClick={() => ask(false)}>
          Keep rule
        </button>
      </div>
    </div>
  );
}
