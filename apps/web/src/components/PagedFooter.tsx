"use client";

import ui from "../app/ui.module.css";

export function PagedFooter({
  shown,
  next,
  loading,
  error,
  pageSize,
  onMore,
  noun,
}: {
  shown: number;
  next: string | null;
  loading: boolean;
  error: string | null;
  pageSize: number;
  onMore: () => void;
  noun: string;
}) {
  return (
    <>
      {error ? (
        <div className={ui.notice} role="alert">
          <p>{error}</p>
          <p>
            <button type="button" className={ui.button} disabled={loading} onClick={onMore}>
              Try again
            </button>
          </p>
        </div>
      ) : null}
      {!loading && shown === 0 && !error ? <p className={ui.summary}>No {noun}</p> : null}
      <div className={ui.actions}>
        {next && !error ? (
          <button type="button" className={ui.button} disabled={loading} onClick={onMore}>
            Load {pageSize} more
          </button>
        ) : null}
        <span className={ui.meta} aria-live="polite">
          {loading && shown === 0
            ? "Loading"
            : `${shown} shown${next ? "" : shown ? " · end of list" : ""}`}
        </span>
      </div>
    </>
  );
}
