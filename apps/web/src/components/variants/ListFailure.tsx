"use client";

import ui from "../../app/ui.module.css";

/** A list whose first page failed: a message for that list, and never an empty list. */
export function ListFailure({
  what,
  error,
  loading,
  onRetry,
}: {
  what: string;
  error: string;
  loading: boolean;
  onRetry: () => void;
}) {
  return (
    <div className={ui.notice} role="alert">
      <p>
        {what} could not be loaded: {error}
      </p>
      <p>
        <button type="button" className={ui.button} disabled={loading} onClick={onRetry}>
          Try again
        </button>
      </p>
    </div>
  );
}
