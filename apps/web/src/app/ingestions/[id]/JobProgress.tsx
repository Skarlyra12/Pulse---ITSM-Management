"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { JobState } from "@/components/JobState";
import type { IngestionJob, QualityReport } from "@/lib/api";
import { callApi } from "@/lib/client";
import { count, instant, shortHash } from "@/lib/format";

import ui from "../../ui.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<IngestionJob["status"]>(["completed", "failed"]);

const REASONS: Record<string, string> = {
  empty_record: "Empty record",
  wrong_field_count: "Wrong number of fields",
  record_not_object: "Record is not an object",
  nesting_too_deep: "Nested too deeply",
  missing_required_field: "Required field missing",
  invalid_value_type: "Value of the wrong type",
  field_too_long: "Value too long",
  invalid_timestamp: "Timestamp not readable",
  timestamp_without_timezone: "Timestamp without a UTC offset",
  nonexistent_local_time: "Local time skipped by a DST change",
  invalid_lifecycle: "Unknown lifecycle value",
};

function Progress({ job }: { job: IngestionJob }) {
  if (job.status === "validating") {
    return <p className={ui.meta}>{count(job.records_processed)} records read so far</p>;
  }
  if (job.status === "processing") {
    return <p className={ui.meta}>{count(job.records_processed)} events loaded so far</p>;
  }
  return null;
}

function Report({ report, jobId }: { report: QualityReport; jobId: string }) {
  const reasons = Object.entries(report.rejections_by_reason);
  return (
    <section className={ui.section} aria-labelledby="quality-report">
      <div className={ui.sectionHead}>
        <h2 id="quality-report">Quality report</h2>
        <span className={ui.meta}>
          {report.parser_version} · {report.policy}
        </span>
      </div>
      <dl className={ui.facts}>
        <div>
          <dt>Source records</dt>
          <dd>{count(report.records_total)}</dd>
        </div>
        <div>
          <dt>Accepted events</dt>
          <dd>{count(report.events_accepted)}</dd>
        </div>
        <div>
          <dt>Rejected records</dt>
          <dd>{count(report.records_rejected)}</dd>
        </div>
        <div>
          <dt>Cases</dt>
          <dd>{count(report.distinct_cases)}</dd>
        </div>
        <div>
          <dt>Activities</dt>
          <dd>{count(report.distinct_activities)}</dd>
        </div>
        <div>
          <dt>Cases with repeated activities</dt>
          <dd>{count(report.cases_with_repeated_activities)}</dd>
        </div>
        <div>
          <dt>Events sharing case and time</dt>
          <dd>{count(report.ambiguous_ordering.events)}</dd>
        </div>
        <div>
          <dt>Duplicate candidates</dt>
          <dd>{count(report.duplicate_candidates.events)}</dd>
        </div>
      </dl>
      <p className={ui.meta}>
        {instant(report.earliest_timestamp)} to {instant(report.latest_timestamp)} · source{" "}
        {report.source.filename} · sha256 {shortHash(report.source.sha256)}
      </p>

      {report.warnings.length > 0 ? (
        <ul className={ui.body}>
          {report.warnings.map((warning) => (
            <li key={warning.code}>
              {warning.message} ({count(warning.count)})
              {warning.sample_sequences.length > 0 ? (
                <span className={ui.meta}> · records {warning.sample_sequences.join(", ")}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {reasons.length > 0 ? (
        <>
          <h3 className={ui.label}>Rejections</h3>
          <table className={ui.table}>
            <thead>
              <tr>
                <th scope="col">Reason</th>
                <th scope="col" className={ui.numeric}>
                  Count
                </th>
              </tr>
            </thead>
            <tbody>
              {reasons.map(([reason, total]) => (
                <tr key={reason}>
                  <th scope="row">{REASONS[reason] ?? reason}</th>
                  <td className={ui.numeric}>{count(total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3 className={ui.label}>First rejected records</h3>
          <table className={ui.table}>
            <thead>
              <tr>
                <th scope="col" className={ui.numeric}>
                  Record
                </th>
                <th scope="col">Field</th>
                <th scope="col">Reason</th>
              </tr>
            </thead>
            <tbody>
              {report.rejection_samples.map((sample) => (
                <tr key={`${sample.source_sequence}-${sample.reason}-${sample.field}`}>
                  <td className={ui.numeric}>{sample.source_sequence}</td>
                  <td className={ui.mono}>{sample.field || "(whole record)"}</td>
                  <td>{REASONS[sample.reason] ?? sample.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className={ui.meta}>
            Record numbers count data records from 1 in source order. The complete list is at
            /api/v1/ingestions/{jobId}/rejections
          </p>
        </>
      ) : null}
    </section>
  );
}

export function JobProgress({ initial }: { initial: IngestionJob }) {
  const [job, setJob] = useState(initial);
  const [report, setReport] = useState<QualityReport | null>(null);
  const [pollFailed, setPollFailed] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status)) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<IngestionJob>(`/api/v1/ingestions/${job.id}`));
        setPollFailed(false);
      } catch {
        setPollFailed(true);
        setJob((current) => ({ ...current })); // schedule another attempt
      }
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [job]);

  useEffect(() => {
    if (!job.report_available || report) return;
    callApi<QualityReport>(`/api/v1/ingestions/${job.id}/report`)
      .then(setReport)
      .catch(() => setPollFailed(true));
  }, [job.id, job.report_available, report]);

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="import-title">
        <div className={ui.sectionHead}>
          <h1 id="import-title" className={ui.pageTitle}>
            {job.dataset_name}
          </h1>
          <span data-testid="job-state" aria-live="polite">
            <JobState status={job.status} />
          </span>
        </div>
        <p className={ui.meta}>
          {job.source.filename} · {job.source.format.toUpperCase()} · attempt {job.attempts} ·
          started {instant(job.started_at ?? job.created_at)}
        </p>
        <Progress job={job} />
        {pollFailed ? <p className={ui.meta}>Lost contact with the API; retrying</p> : null}
        {job.status === "failed" && job.error ? (
          <div className={ui.notice} role="alert">
            <p>
              <strong>Import failed</strong> · {job.error.detail}
            </p>
            <p className={ui.meta}>Code {job.error.code}</p>
          </div>
        ) : null}
        {job.status === "completed" && job.dataset_id ? (
          <div className={ui.actions}>
            <Link href={`/datasets/${job.dataset_id}`} className={ui.buttonPrimary}>
              Explore events
            </Link>
          </div>
        ) : null}
      </section>
      {report ? <Report report={report} jobId={job.id} /> : null}
    </div>
  );
}
