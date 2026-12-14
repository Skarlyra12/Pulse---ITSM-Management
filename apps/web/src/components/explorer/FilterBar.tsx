"use client";

import { type FormEvent, useId, useState } from "react";

import { MAX_THRESHOLD, parseThreshold } from "@/lib/explorer";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./explorer.module.css";

export type Thresholds = { minActivity: number; minTransition: number };

/** Two absolute thresholds, validated as whole counts of at least 1 before they apply. */
export function FilterBar({
  value,
  onApply,
}: {
  value: Thresholds;
  onApply: (next: Thresholds) => void;
}) {
  const activityId = useId();
  const transitionId = useId();
  const errorId = useId();
  const [activity, setActivity] = useState(String(value.minActivity));
  const [transition, setTransition] = useState(String(value.minTransition));
  const [error, setError] = useState<string | null>(null);
  // Follow thresholds set elsewhere (a suggestion, a reset, a shared URL).
  const [applied, setApplied] = useState(value);
  if (applied.minActivity !== value.minActivity || applied.minTransition !== value.minTransition) {
    setApplied(value);
    setActivity(String(value.minActivity));
    setTransition(String(value.minTransition));
    setError(null);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    // The same rule as the URL and the API: whole numbers, written plainly.
    const minActivity = parseThreshold(activity.trim());
    const minTransition = parseThreshold(transition.trim());
    if (minActivity === null || minTransition === null) {
      setError(`Thresholds are whole numbers from 1 to ${count(MAX_THRESHOLD)}`);
      return;
    }
    setError(null);
    onApply({ minActivity, minTransition });
  }

  const isComplete = value.minActivity === 1 && value.minTransition === 1;
  return (
    <form className={styles.filters} onSubmit={submit} aria-label="Filter the graph">
      <label className={styles.threshold} htmlFor={activityId}>
        Hide activities with fewer events than
        <input
          id={activityId}
          inputMode="numeric"
          value={activity}
          onChange={(event) => setActivity(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
        />
      </label>
      <label className={styles.threshold} htmlFor={transitionId}>
        Hide transitions observed fewer times than
        <input
          id={transitionId}
          inputMode="numeric"
          value={transition}
          onChange={(event) => setTransition(event.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
        />
      </label>
      <button type="submit" className={ui.button}>
        Apply
      </button>
      <button
        type="button"
        className={ui.button}
        disabled={isComplete}
        onClick={() => onApply({ minActivity: 1, minTransition: 1 })}
      >
        Show the complete model
      </button>
      {error ? (
        <p id={errorId} role="alert" className={ui.meta}>
          {error}
        </p>
      ) : null}
    </form>
  );
}
