"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";

import styles from "@/components/analytics/analytics.module.css";
import { ActivityName } from "@/components/ActivityName";
import type { Bottlenecks } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count, counted, duration } from "@/lib/format";

import ui from "../../ui.module.css";

const STATISTICS = [
  ["median", "Median"],
  ["p90", "90th percentile"],
  ["p95", "95th percentile"],
  ["mean", "Mean"],
  ["total", "Total time"],
] as const;
type Statistic = (typeof STATISTICS)[number][0];

/** Transitions ranked by a stated statistic: where cases were observed to wait. */
export function BottleneckList({ resultId }: { resultId: string }) {
  const statisticId = useId();
  const samplesId = useId();
  const [statistic, setStatistic] = useState<Statistic>("median");
  const [minSamples, setMinSamples] = useState("5");
  const [page, setPage] = useState<{ key: string; value: Bottlenecks | string } | null>(null);
  const samples = /^[1-9][0-9]{0,5}$/.test(minSamples) ? Number(minSamples) : null;
  const key = `${statistic}:${samples}`;

  useEffect(() => {
    if (samples === null) return;
    let cancelled = false;
    const params = new URLSearchParams({ statistic, min_samples: String(samples), limit: "10" });
    callApi<Bottlenecks>(`/api/v1/analytics/${resultId}/bottlenecks?${params}`)
      .then((value) => !cancelled && setPage({ key, value }))
      .catch((problem: unknown) => {
        if (!cancelled) setPage({ key, value: problem instanceof ApiProblem ? problem.message : "The ranking could not be loaded" });
      });
    return () => {
      cancelled = true;
    };
  }, [resultId, statistic, samples, key]);

  const current = page?.key === key ? page.value : null;
  const label = STATISTICS.find(([value]) => value === statistic)?.[1] ?? statistic;
  return (
    <section className={ui.section} aria-labelledby="bottlenecks-title">
      <div className={ui.sectionHead}>
        <h2 id="bottlenecks-title">Where cases wait</h2>
        <span className={ui.meta}>transitions ranked by the time between their two events</span>
      </div>
      <div className={styles.filters}>
        <div className={ui.field}>
          <label className={ui.label} htmlFor={statisticId}>
            Rank by
          </label>
          <select id={statisticId} className={ui.select} value={statistic} onChange={(e) => setStatistic(e.target.value as Statistic)}>
            {STATISTICS.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        </div>
        <div className={ui.field}>
          <label className={ui.label} htmlFor={samplesId}>
            At least this many pairs
          </label>
          <input
            id={samplesId}
            className={ui.input}
            inputMode="numeric"
            value={minSamples}
            onChange={(e) => setMinSamples(e.target.value)}
            aria-invalid={samples === null || undefined}
            style={{ maxWidth: 120 }}
          />
        </div>
      </div>
      {samples === null ? (
        <p className={ui.meta} role="alert">
          A whole number of pairs, from 1
        </p>
      ) : current === null ? (
        <p className={ui.meta} role="status">
          Loading the ranking
        </p>
      ) : typeof current === "string" ? (
        <div className={ui.notice} role="alert">
          <p>{current}</p>
        </div>
      ) : (
        <>
          <p className={styles.interpretation}>{current.interpretation}</p>
          <div className={ui.tableWrap}>
            <table className={ui.table}>
              <thead>
                <tr>
                  <th scope="col">Rank</th>
                  <th scope="col">Transition</th>
                  <th scope="col" className={ui.numeric}>
                    {label}
                  </th>
                  {statistic === "median" ? null : (
                    <th scope="col" className={ui.numeric}>
                      Median
                    </th>
                  )}
                  <th scope="col" className={ui.numeric}>
                    Pairs
                  </th>
                </tr>
              </thead>
              <tbody>
                {current.items.map((item) => (
                  <tr key={item.transition.edge_id}>
                    <td className={styles.rank}>
                      {item.rank}
                      {item.tied ? <span title="Tied with another transition"> =</span> : null}
                      {item.tied ? <span className={ui.visuallyHidden}> (tied)</span> : null}
                    </td>
                    <th scope="row">
                      <Link href={`/analytics/${resultId}/transitions/${item.transition.edge_id}`}>
                        <ActivityName activity={item.transition.source.activity} lifecycle={item.transition.source.lifecycle} />
                        {" → "}
                        <ActivityName activity={item.transition.target.activity} lifecycle={item.transition.target.lifecycle} />
                      </Link>
                    </th>
                    <td className={ui.numeric}>{duration(Number(item.value_us))}</td>
                    {statistic === "median" ? null : (
                      <td className={ui.numeric}>{duration(item.transition.elapsed.median_us)}</td>
                    )}
                    <td className={ui.numeric}>{count(item.transition.elapsed.count)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={ui.meta}>
            {counted(current.ranked, "transition")} of {count(current.considered)} have {samples} pairs or more;{" "}
            {counted(current.below_min_samples, "transition")} with fewer are left out
          </p>
        </>
      )}
    </section>
  );
}
