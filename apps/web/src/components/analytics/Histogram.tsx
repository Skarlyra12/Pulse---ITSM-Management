import { count, duration } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./analytics.module.css";

function binLabel(edges: number[], index: number): string {
  const low = edges[index] ?? 0;
  const high = edges[index + 1];
  if (high === undefined) return `${duration(low)} or more`;
  return low === 0 ? `under ${duration(high)}` : `${duration(low)} to under ${duration(high)}`;
}

/** Counts per fixed bin, as a table: the bar repeats the count, it never replaces it. */
export function Histogram({ edges, counts, caption }: { edges: number[]; counts: number[]; caption: string }) {
  const largest = Math.max(1, ...counts);
  return (
    <table className={`${ui.table} ${styles.histogram}`}>
      <caption className={ui.visuallyHidden}>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Duration</th>
          <th scope="col" className={ui.numeric}>
            Count
          </th>
          <th scope="col" aria-hidden="true" />
        </tr>
      </thead>
      <tbody>
        {counts.map((value, index) => (
          <tr key={edges[index]}>
            <th scope="row" className={ui.nowrap}>
              {binLabel(edges, index)}
            </th>
            <td className={ui.numeric}>{count(value)}</td>
            <td aria-hidden="true" className={styles.barCell}>
              {value > 0 ? <span className={styles.bar} style={{ width: `${(value / largest) * 100}%` }} /> : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
