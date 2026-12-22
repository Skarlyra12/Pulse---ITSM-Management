import Link from "next/link";

import { count } from "@/lib/format";
import { ordinal } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import styles from "./variants.module.css";

/**
 * A sequence written as a line of text. `steps` are the first steps in order, so that the
 * occurrence number of a repeated activity can be counted from them.
 */
export function TraceLine({
  label,
  steps,
  hidden = 0,
  moreHref,
}: {
  /** The accessible name, "Steps of variant 3". */
  label: string;
  steps: string[];
  /** Steps after the shown ones. */
  hidden?: number;
  moreHref?: string;
}) {
  const occurred = new Map<string, number>();
  return (
    // Safari drops the list role of a list without markers: it is said again.
    <ol className={styles.trace} role="list" aria-label={label}>
      {steps.map((activity, index) => {
        const times = (occurred.get(activity) ?? 0) + 1;
        occurred.set(activity, times);
        return (
          <li key={index}>
            {activity}
            {times > 1 ? " " : null}
            {times > 1 ? (
              <span className={styles.times}>
                <span aria-hidden="true">({times})</span>
                <span className={ui.visuallyHidden}>{ordinal(times)} time</span>
              </span>
            ) : null}
          </li>
        );
      })}
      {hidden > 0 && moreHref ? (
        <li key="more">
          <Link href={moreHref}>and {count(hidden)} more</Link>
        </li>
      ) : null}
    </ol>
  );
}
