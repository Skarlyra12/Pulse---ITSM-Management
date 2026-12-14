import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { apiGet, type DatasetDetail } from "@/lib/api";
import { bytes, count, instant, shortHash } from "@/lib/format";

import ui from "../../ui.module.css";
import { DeleteDataset } from "./DeleteDataset";
import { EventsTable } from "./EventsTable";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Dataset" };

export default async function DatasetPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const result = await apiGet<DatasetDetail>(`/api/v1/datasets/${encodeURIComponent(id)}`);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The dataset cannot be shown while the API is unavailable</p>;
  }
  const dataset = result.data;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="dataset-title">
        <div className={ui.sectionHead}>
          <h1 id="dataset-title" className={ui.pageTitle}>
            {dataset.name} <span className={ui.meta}>v{dataset.version}</span>
          </h1>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Events</dt>
            <dd>{count(dataset.event_count)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(dataset.case_count)}</dd>
          </div>
          <div>
            <dt>Activities</dt>
            <dd>{count(dataset.activity_count)}</dd>
          </div>
        </dl>
        <p className={ui.meta}>
          {instant(dataset.earliest_timestamp)} to {instant(dataset.latest_timestamp)}
        </p>
        <p className={ui.meta}>
          Imported {instant(dataset.published_at)} from {dataset.source.filename} (
          {dataset.source.format.toUpperCase()}, {bytes(dataset.source.bytes)}, sha256{" "}
          {shortHash(dataset.source.sha256)}) · {dataset.parser_version}
        </p>
      </section>

      <EventsTable datasetId={dataset.id} />

      <section className={ui.section} aria-labelledby="danger-zone">
        <h2 id="danger-zone" className={ui.label}>
          Delete
        </h2>
        <DeleteDataset id={dataset.id} name={dataset.name} events={dataset.event_count} />
      </section>
    </div>
  );
}
