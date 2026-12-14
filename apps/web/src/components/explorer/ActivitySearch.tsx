"use client";

import { useId, useState } from "react";

import { activityLabel, type GraphView, type Selection } from "@/lib/explorer";

import styles from "./explorer.module.css";

const MAX_MATCHES = 8;

/** Find an activity of the view by name; Enter picks the first match. */
export function ActivitySearch({
  view,
  onSelect,
}: {
  view: GraphView;
  onSelect: (selection: Selection) => void;
}) {
  const inputId = useId();
  const listId = useId();
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const matches = needle
    ? view.activities.filter((a) => activityLabel(a).toLowerCase().includes(needle)).slice(0, MAX_MATCHES)
    : [];

  function pick(id: string) {
    onSelect({ kind: "activity", id });
    setQuery("");
  }

  return (
    <div className={styles.search}>
      <label htmlFor={inputId}>Find an activity</label>
      <input
        id={inputId}
        type="search"
        value={query}
        autoComplete="off"
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && matches[0]) {
            event.preventDefault();
            pick(matches[0].id);
          }
          if (event.key === "Escape") setQuery("");
        }}
      />
      {needle ? (
        <ul id={listId} className={styles.matches} aria-label="Matching activities">
          {matches.length === 0 ? (
            <li className={styles.noMatch}>
              No activity in this view matches
            </li>
          ) : (
            matches.map((a) => (
              <li key={a.id}>
                <button type="button" onClick={() => pick(a.id)}>
                  {activityLabel(a)}
                </button>
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  );
}
