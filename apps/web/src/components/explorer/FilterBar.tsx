"use client";

import { type FormEvent, useId, useState } from "react";

import { MAX_THRESHOLD, parseThreshold, thresholdText, type UrlThreshold } from "@/lib/explorer";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./explorer.module.css";

export type Thresholds = { minActivity: number; minTransition: number };

const RANGE = `from 1 to ${count(MAX_THRESHOLD)}`;

/** Why a link's thresholds loaded nothing, or null when both are counts. */
export function unreadableMessage(value: { minActivity: UrlThreshold; minTransition: UrlThreshold }): string | null {
  const quote = (text: string) => `“${text.length > 32 ? `${text.slice(0, 32)}…` : text}”`;
  const found = [
    typeof value.minActivity === "number" ? null : `activity threshold ${quote(value.minActivity.unreadable)}`,
    typeof value.minTransition === "number" ? null : `transition threshold ${quote(value.minTransition.unreadable)}`,
  ].filter((part): part is string => part !== null);
  if (found.length === 0) return null;
  const are = found.length === 1 ? `is not a whole number ${RANGE}` : `are not whole numbers ${RANGE}`;
  return `This link's ${found.join(" and ")} ${are}, so no view was loaded. Correct it and apply, or show the complete model`;
}

/**
 * Two absolute thresholds, validated as whole counts of at least 1 before they apply. A
 * threshold a link carried that is not a count is shown as found, marked, and explained.
 */
export function FilterBar({
  value,
  onApply,
}: {
  value: { minActivity: UrlThreshold; minTransition: UrlThreshold };
  onApply: (next: Thresholds) => void;
}) {
  const activityId = useId();
  const transitionId = useId();
  const errorId = useId();
  const shown = `${thresholdText(value.minActivity)}\u0000${thresholdText(value.minTransition)}`;
  const [activity, setActivity] = useState(thresholdText(value.minActivity));
  const [transition, setTransition] = useState(thresholdText(value.minTransition));
  const [error, setError] = useState<string | null>(() => unreadableMessage(value));
  // Follow thresholds set elsewhere (a suggestion, a reset, a shared URL).
  const [applied, setApplied] = useState(shown);
  if (applied !== shown) {
    setApplied(shown);
    setActivity(thresholdText(value.minActivity));
    setTransition(thresholdText(value.minTransition));
    setError(unreadableMessage(value));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    // The same rule as the URL and the API: whole numbers, written plainly.
    const minActivity = parseThreshold(activity.trim());
    const minTransition = parseThreshold(transition.trim());
    if (minActivity === null || minTransition === null) {
      setError(`Thresholds are whole numbers ${RANGE}`);
      return;
    }
    setError(null);
    onApply({ minActivity, minTransition });
  }

  const isComplete = value.minActivity === 1 && value.minTransition === 1;
  // Marked while the message stands: only the input whose text is not a threshold.
  const activityInvalid = error !== null && parseThreshold(activity.trim()) === null;
  const transitionInvalid = error !== null && parseThreshold(transition.trim()) === null;
  return (
    <form className={styles.filters} onSubmit={submit} aria-label="Filter the graph">
      <label className={styles.threshold} htmlFor={activityId}>
        Hide activities with fewer events than
        <input
          id={activityId}
          inputMode="numeric"
          value={activity}
          onChange={(event) => setActivity(event.target.value)}
          aria-invalid={activityInvalid || undefined}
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
          aria-invalid={transitionInvalid || undefined}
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
        <p id={errorId} role="alert" className={`${ui.meta} ${styles.filterError}`}>
          {error}
        </p>
      ) : null}
    </form>
  );
}
