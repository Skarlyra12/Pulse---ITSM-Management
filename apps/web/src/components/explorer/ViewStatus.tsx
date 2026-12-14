import { count, counted } from "@/lib/format";
import type { GraphView } from "@/lib/explorer";

import styles from "./explorer.module.css";

/** Whether the drawing is the whole discovered model, and if not, exactly what is left out. */
export function ViewStatus({ view }: { view: GraphView }) {
  const c = view.counts;
  if (view.complete) {
    return (
      <div className={styles.status} data-complete="true" role="status">
        <span className={styles.statusTitle}>Complete model</span>
        <span>
          All {counted(c.total_activities, "activity", "activities")} and{" "}
          {counted(c.total_transitions, "transition")} are shown
        </span>
        <span className={styles.count}>
          {counted(c.model_events, "event")} in {counted(c.model_cases, "case")}
        </span>
      </div>
    );
  }
  const reasons = [
    c.hidden_activities > 0 &&
      `${counted(c.hidden_activities, "activity", "activities")} with fewer than ${counted(view.filter.min_activity_occurrences, "event")}`,
    c.hidden_transitions_below_threshold > 0 &&
      `${counted(c.hidden_transitions_below_threshold, "transition")} observed fewer than ${counted(view.filter.min_transition_occurrences, "time")}`,
    c.hidden_transitions_with_hidden_activity > 0 &&
      `${counted(c.hidden_transitions_with_hidden_activity, "transition")} to or from a hidden activity`,
  ].filter(Boolean);
  return (
    <div className={styles.status} data-complete="false" role="status">
      <span className={styles.statusTitle}>Partial view</span>
      <span>
        {count(c.visible_activities)} of {counted(c.total_activities, "activity", "activities")} and{" "}
        {count(c.visible_transitions)} of {counted(c.total_transitions, "transition")}{" "}
        are shown. Hidden: {reasons.join("; ")}
      </span>
      <span className={styles.count}>
        Counts are the complete model&apos;s: {counted(c.model_events, "event")} in{" "}
        {counted(c.model_cases, "case")}
      </span>
    </div>
  );
}
