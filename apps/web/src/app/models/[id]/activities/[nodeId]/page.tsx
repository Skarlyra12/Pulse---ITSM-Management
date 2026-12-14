import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActivityName } from "@/components/ActivityName";
import { CaseCounts } from "@/components/CaseCounts";
import { type Activity, apiGet } from "@/lib/api";
import { count } from "@/lib/format";

import ui from "../../../../ui.module.css";
import { ActivityEvents } from "./ActivityEvents";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Activity evidence" };

export default async function ActivityPage({
  params,
}: {
  params: Promise<{ id: string; nodeId: string }>;
}) {
  const { id, nodeId } = await params;
  const base = `/api/v1/models/${encodeURIComponent(id)}/activities/${encodeURIComponent(nodeId)}`;
  const result = await apiGet<Activity>(base);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The activity cannot be shown while the API is unavailable</p>;
  }
  const activity = result.data;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="activity-title">
        <div className={ui.sectionHead}>
          <h1 id="activity-title" className={ui.pageTitle}>
            <ActivityName activity={activity.activity} lifecycle={activity.lifecycle} />
          </h1>
          <Link href={`/models/${id}`}>Back to the model</Link>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Events</dt>
            <dd>{count(activity.occurrences)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(activity.cases)}</dd>
          </div>
          <div>
            <dt>Starts a case</dt>
            <dd>{count(activity.starts)}</dd>
          </div>
          <div>
            <dt>Ends a case</dt>
            <dd>{count(activity.ends)}</dd>
          </div>
        </dl>
      </section>
      <CaseCounts path={`${base}/cases`} unit="Events" />
      <ActivityEvents path={`${base}/events`} />
    </div>
  );
}
