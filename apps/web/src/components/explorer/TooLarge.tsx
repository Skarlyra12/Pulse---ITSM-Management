import Link from "next/link";

import { counted } from "@/lib/format";
import type { ViewTooLarge } from "@/lib/explorer";

import ui from "../../app/ui.module.css";
import styles from "./explorer.module.css";

/** The fallback for a view too large to draw: never a truncated graph. */
export function TooLarge({
  refusal,
  modelId,
  onApply,
}: {
  refusal: ViewTooLarge;
  modelId: string;
  onApply: (minActivity: number, minTransition: number) => void;
}) {
  const suggested = refusal.suggested_filter;
  const activities = (n: number) => counted(n, "activity", "activities");
  const transitions = (n: number) => counted(n, "transition");
  return (
    <div className={styles.refusal} role="alert">
      <p>
        <strong>Too large to draw.</strong> These thresholds leave {activities(refusal.visible_activities)}{" "}
        and {transitions(refusal.visible_transitions)}; the explorer draws at most{" "}
        {activities(refusal.max_activities)} and {transitions(refusal.max_transitions)}. Nothing has
        been cut: raise the thresholds, or read the complete model as ranked tables.
      </p>
      {refusal.suggested_visible_activities === 0 ? (
        // Every threshold that fits hides everything: more activities share the count at the
        // cut-off than the budget allows. Offering it would lead to an empty drawing.
        <p>
          No threshold fits and still shows an activity: the most frequent activities share one
          count, and there are more of them than the explorer draws. The ranked tables list them
          all.
        </p>
      ) : null}
      <div className={ui.actions}>
        {refusal.suggested_visible_activities > 0 ? (
          <button
            type="button"
            className={ui.buttonPrimary}
            onClick={() => onApply(suggested.min_activity_occurrences, suggested.min_transition_occurrences)}
          >
            Show activities with at least {counted(suggested.min_activity_occurrences, "event")} and
            transitions seen at least {counted(suggested.min_transition_occurrences, "time")} (
            {activities(refusal.suggested_visible_activities)},{" "}
            {transitions(refusal.suggested_visible_transitions)})
          </button>
        ) : null}
        <Link href={`/models/${modelId}`}>Open the ranked tables</Link>
      </div>
    </div>
  );
}
