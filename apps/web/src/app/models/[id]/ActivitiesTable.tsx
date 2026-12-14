"use client";

import Link from "next/link";

import { ActivityName } from "@/components/ActivityName";
import { PagedFooter } from "@/components/PagedFooter";
import type { Activity } from "@/lib/api";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../ui.module.css";

const PAGE_SIZE = 50;

export function ActivitiesTable({ modelId }: { modelId: string }) {
  const page = usePaged<Activity>(`/api/v1/models/${modelId}/activities`, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="activities">
      <div className={ui.sectionHead}>
        <h2 id="activities">Activities</h2>
        <span className={ui.meta}>most frequent first · open one for its events</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">Activity</th>
              <th scope="col" className={ui.numeric}>
                Events
              </th>
              <th scope="col" className={ui.numeric}>
                Cases
              </th>
              <th scope="col" className={ui.numeric}>
                Starts
              </th>
              <th scope="col" className={ui.numeric}>
                Ends
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((activity) => (
              <tr key={activity.id}>
                <th scope="row">
                  <Link href={`/models/${modelId}/activities/${activity.id}`}>
                    <ActivityName activity={activity.activity} lifecycle={activity.lifecycle} />
                  </Link>
                </th>
                <td className={ui.numeric}>{count(activity.occurrences)}</td>
                <td className={ui.numeric}>{count(activity.cases)}</td>
                <td className={ui.numeric}>{count(activity.starts)}</td>
                <td className={ui.numeric}>{count(activity.ends)}</td>
              </tr>
            ))}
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
