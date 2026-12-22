import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { projectionLabel } from "@/components/ActivityName";
import { apiGet, type DatasetDetail, type ProcessModel } from "@/lib/api";
import { count, instant, shortHash } from "@/lib/format";

import ui from "../../ui.module.css";
import { ActivitiesTable } from "./ActivitiesTable";
import { TransitionsTable } from "./TransitionsTable";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Process model" };

export default async function ModelPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = await apiGet<ProcessModel>(`/api/v1/models/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The model cannot be shown while the API is unavailable</p>;
  }
  const model = result.data;
  const dataset = await apiGet<DatasetDetail>(`/api/v1/datasets/${model.dataset_id}`);
  const datasetName = dataset.kind === "ok" ? `${dataset.data.name} v${dataset.data.version}` : "the dataset";
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="model-title">
        <div className={ui.sectionHead}>
          <h1 id="model-title" className={ui.pageTitle}>
            Directly-follows graph
          </h1>
          <span className={ui.actions}>
            <Link href={`/models/${model.id}/explore`} className={ui.buttonPrimary}>
              Explore the graph
            </Link>
            <Link href={`/models/${model.id}/analytics`}>Performance analytics</Link>
            <Link href={`/datasets/${model.dataset_id}#variants`}>Variants</Link>
            <Link href={`/datasets/${model.dataset_id}`}>{datasetName}</Link>
          </span>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Events</dt>
            <dd>{count(model.events)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(model.cases)}</dd>
          </div>
          <div>
            <dt>Activities</dt>
            <dd>{count(model.activities)}</dd>
          </div>
          <div>
            <dt>Distinct transitions</dt>
            <dd>{count(model.transitions)}</dd>
          </div>
          <div>
            <dt>Start activities</dt>
            <dd>{count(model.start_activities)}</dd>
          </div>
          <div>
            <dt>End activities</dt>
            <dd>{count(model.end_activities)}</dd>
          </div>
        </dl>
        <p className={ui.body}>
          A transition counts two events of the same case, one directly after the other. The graph
          records observed successions; it does not show causes, choices or parallel work, and a
          case&apos;s first and last events are only where the log begins and ends it.
        </p>
        <p className={ui.meta}>
          Nodes: {projectionLabel(model.config)} · {model.algorithm} {model.algorithm_version}
          {model.current ? "" : " (an older version of the algorithm)"} · checksum{" "}
          {shortHash(model.checksum)} · computed {instant(model.created_at)}
        </p>
      </section>
      <ActivitiesTable modelId={model.id} />
      <TransitionsTable modelId={model.id} />
    </div>
  );
}
