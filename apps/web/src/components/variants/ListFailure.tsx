"use client";

import ui from "../../app/ui.module.css";

/** A list whose first page failed: a message for that list, and never an empty list. */
export function ListFailure({
  what,
  error,
  loading,
  onRetry,
  announce = true,
  retryName,
}: {
  /** The button's accessible name, where several can be on one page. It starts with "Try again". */
  retryName?: string;
  what: string;
  error: string;
  loading: boolean;
  onRetry: () => void;
  /** False where the caller announces the failure in a live region of its own. */
  announce?: boolean;
}) {
  return (
    <div className={ui.notice} role={announce ? "alert" : undefined}>
      <p>
        {what} could not be loaded: {error}
      </p>
      <p>
        <button type="button" className={ui.button} disabled={loading} aria-label={retryName} onClick={onRetry}>
          Try again
        </button>
      </p>
    </div>
  );
}
