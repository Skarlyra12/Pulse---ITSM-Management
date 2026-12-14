"use client";

import { activityLabel, type GraphView, type Selection } from "@/lib/explorer";
import { count } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./explorer.module.css";

/** The same view as tables: a complete alternative to the canvas, operable by keyboard. */
export function ElementList({
  view,
  selection,
  onSelect,
}: {
  view: GraphView;
  selection: Selection;
  onSelect: (selection: Selection) => void;
}) {
  const names = new Map(view.activities.map((a) => [a.id, activityLabel(a)]));
  const byOccurrences = <T extends { occurrences: number }>(items: T[]) =>
    [...items].sort((a, b) => b.occurrences - a.occurrences);
  return (
    <div className={styles.list}>
      <h2>Activities in this view</h2>
      <div className={ui.tableWrap}>
        <table className={ui.table}>
          <thead>
            <tr>
              <th scope="col">Activity</th>
              <th scope="col" className={ui.numeric}>Events</th>
              <th scope="col" className={ui.numeric}>Cases</th>
              <th scope="col" className={ui.numeric}>Starts</th>
              <th scope="col" className={ui.numeric}>Ends</th>
            </tr>
          </thead>
          <tbody>
            {byOccurrences(view.activities).map((a) => (
              <tr key={a.id}>
                <th scope="row">
                  <button
                    type="button"
                    className={styles.pick}
                    aria-pressed={selection?.kind === "activity" && selection.id === a.id}
                    onClick={() => onSelect({ kind: "activity", id: a.id })}
                  >
                    {activityLabel(a)}
                  </button>
                </th>
                <td className={ui.numeric}>{count(a.occurrences)}</td>
                <td className={ui.numeric}>{count(a.cases)}</td>
                <td className={ui.numeric}>{count(a.starts)}</td>
                <td className={ui.numeric}>{count(a.ends)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2>Transitions in this view</h2>
      <div className={ui.tableWrap}>
        <table className={ui.table}>
          <thead>
            <tr>
              <th scope="col">From and to</th>
              <th scope="col" className={ui.numeric}>Times</th>
              <th scope="col" className={ui.numeric}>Cases</th>
            </tr>
          </thead>
          <tbody>
            {byOccurrences(view.transitions).map((t) => (
              <tr key={t.id}>
                <th scope="row">
                  <button
                    type="button"
                    className={styles.pick}
                    aria-pressed={selection?.kind === "transition" && selection.id === t.id}
                    onClick={() => onSelect({ kind: "transition", id: t.id })}
                  >
                    {names.get(t.source)} → {names.get(t.target)}
                  </button>
                </th>
                <td className={ui.numeric}>{count(t.occurrences)}</td>
                <td className={ui.numeric}>{count(t.cases)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
