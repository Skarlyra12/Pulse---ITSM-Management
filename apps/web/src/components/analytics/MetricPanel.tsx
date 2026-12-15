import type { MetricView } from "@/lib/api";
import { count, duration } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./analytics.module.css";
import { Histogram } from "./Histogram";
import { excluded, unavailable } from "./text";

/** What a measure covers, what it left out and why, and its distribution. */
export function MetricPanel({
  metric,
  unit,
  edges,
  label,
}: {
  metric: MetricView;
  unit: string;
  edges?: number[];
  label: string;
}) {
  if (!metric.available) {
    return (
      <p className={styles.unavailable}>
        <strong>Not available.</strong> {unavailable(metric.reason)}
      </p>
    );
  }
  const left = Object.entries(metric.excluded).filter(([, n]) => n > 0);
  const d = metric.distribution;
  return (
    <div className={styles.metric}>
      <p className={ui.meta}>
        {count(metric.eligible)} of {count(metric.considered)} {unit} measured
        {left.length
          ? `; left out: ${left.map(([reason, n]) => `${count(n)} ${excluded(reason)}`).join("; ")}`
          : ""}
      </p>
      {d ? (
        <>
          <dl className={ui.facts}>
            {(
              [
                ["Median", d.median_us],
                ["90th percentile", d.p90_us],
                ["95th percentile", d.p95_us],
                ["Mean", d.mean_us],
                ["Shortest", d.min_us],
                ["Longest", d.max_us],
              ] as const
            ).map(([name, value]) => (
              <div key={name}>
                <dt>{name}</dt>
                <dd>{duration(value)}</dd>
              </div>
            ))}
          </dl>
          {d.zero > 0 ? <p className={ui.meta}>{count(d.zero)} at the same instant (0 s)</p> : null}
          {edges ? <Histogram edges={edges} counts={d.histogram} caption={`${label}: count per duration`} /> : null}
        </>
      ) : (
        <p className={ui.meta}>No value to measure</p>
      )}
    </div>
  );
}
