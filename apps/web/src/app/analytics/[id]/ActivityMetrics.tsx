"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import type { ActivityMetricItem, MetricView } from "@/lib/api";
import { count, duration, share } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../ui.module.css";

const PAGE_SIZE = 50;

function Measured({ metric }: { metric: MetricView }) {
  if (!metric.available) return <span className={ui.meta}>not recorded</span>;
  if (!metric.distribution) return <span className={ui.meta}>none of {count(metric.considered)}</span>;
  return (
    <>
      {duration(metric.distribution.median_us)}{" "}
      <span className={ui.meta}>
        (n {count(metric.eligible)} of {count(metric.considered)})
      </span>
    </>
  );
}

/** Executions, rework, and processing and waiting medians where the log records starts. */
export function ActivityMetrics({ resultId }: { resultId: string }) {
  const page = usePaged<ActivityMetricItem>(`/api/v1/analytics/${resultId}/activities`, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="activities-title">
      <div className={ui.sectionHead}>
        <h2 id="activities-title">Activities</h2>
        <span className={ui.meta}>processing and waiting only where start events are recorded</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Activity</th>
              <th scope="col" className={ui.numeric}>
                Executions
              </th>
              <th scope="col" className={ui.numeric}>
                Cases with rework
              </th>
              <th scope="col" className={ui.numeric}>
                Median processing
              </th>
              <th scope="col" className={ui.numeric}>
                Median waiting
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((activity) => {
              const node = activity.nodes[0];
              return (
                <tr key={activity.activity}>
                  <th scope="row">
                    {node ? (
                      <Link href={`/analytics/${resultId}/activities/${node.id}`}>{activity.activity}</Link>
                    ) : (
                      activity.activity
                    )}
                  </th>
                  <td className={ui.numeric}>{count(activity.executions)}</td>
                  <td className={ui.numeric}>
                    {count(activity.rework_cases)} <span className={ui.meta}>({share(activity.rework_cases, activity.cases)})</span>
                  </td>
                  <td className={ui.numeric}>
                    <Measured metric={activity.processing} />
                  </td>
                  <td className={ui.numeric}>
                    <Measured metric={activity.waiting} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="activities"
      />
    </section>
  );
}
