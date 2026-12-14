import Link from "next/link";

import { JobState } from "@/components/JobState";
import {
  type ApiResult,
  apiGet,
  type ComponentCheck,
  type DatasetSummary,
  getReadiness,
  type IngestionJob,
  type ReadinessReport,
} from "@/lib/api";
import { count, instant } from "@/lib/format";

import styles from "./page.module.css";
import ui from "./ui.module.css";

// Live state: render on every request, never from a build-time cache.
export const dynamic = "force-dynamic";

/** What each readiness check verifies, in plain words. Unknown checks show their name. */
const CHECK_LABELS: Record<string, { label: string; verifies: string }> = {
  database: { label: "Database", verifies: "PostgreSQL accepts connections and answers a query" },
  migrations: {
    label: "Schema migrations",
    verifies: "The schema is at the revision this build expects",
  },
  redis: { label: "Redis", verifies: "The background job broker answers PING" },
};

function formatMs(value: number): string {
  return value < 10 ? value.toFixed(1) : Math.round(value).toString();
}

function CheckRow({ check }: { check: ComponentCheck }) {
  const known = CHECK_LABELS[check.name];
  const passed = check.status === "pass";
  return (
    <tr>
      <th scope="row">
        <span className={styles.checkName}>{known?.label ?? check.name}</span>
        {known ? <span className={styles.checkVerifies}>{known.verifies}</span> : null}
      </th>
      <td>
        <span className={passed ? ui.pass : ui.fail}>
          <span className={ui.marker} aria-hidden="true" />
          {passed ? "Passing" : "Failing"}
        </span>
      </td>
      <td className={ui.numeric}>{formatMs(check.duration_ms)} ms</td>
      <td className={styles.detail}>{check.detail ?? ""}</td>
    </tr>
  );
}

function Summary({ report }: { report: ReadinessReport }) {
  const failing = report.checks.filter((check) => check.status !== "pass").length;
  const slowest = Math.max(0, ...report.checks.map((check) => check.duration_ms));
  if (failing === 0) {
    return (
      <p className={ui.summary}>
        All {report.checks.length} dependency checks passed. The slowest took {formatMs(slowest)}{" "}
        ms.
      </p>
    );
  }
  return (
    <p className={ui.summary}>
      {failing} of {report.checks.length} dependency checks failed. This instance should not
      receive traffic until they pass.
    </p>
  );
}

function SystemStatus({ result }: { result: Awaited<ReturnType<typeof getReadiness>> }) {
  const checkedAt = `${new Date().toISOString().slice(11, 19)} UTC`;
  return (
    <section className={ui.section} aria-labelledby="system-status">
      <div className={ui.sectionHead}>
        <h2 id="system-status">System status</h2>
        {result.kind === "report" ? (
          <span
            data-testid="overall-status"
            className={result.report.status === "ready" ? styles.statePass : styles.stateFail}
          >
            {result.report.status === "ready" ? "Ready" : "Not ready"}
          </span>
        ) : (
          <span data-testid="overall-status" className={styles.stateFail}>
            Unavailable
          </span>
        )}
      </div>
      {result.kind === "report" ? (
        <>
          <Summary report={result.report} />
          <table className={styles.checks}>
            <thead>
              <tr>
                <th scope="col">Check</th>
                <th scope="col" className={styles.colResult}>
                  Result
                </th>
                <th scope="col" className={`${styles.colTime} ${styles.alignEnd}`}>
                  Time
                </th>
                <th scope="col" className={styles.colDetail}>
                  Detail
                </th>
              </tr>
            </thead>
            <tbody>
              {result.report.checks.map((check) => (
                <CheckRow key={check.name} check={check} />
              ))}
            </tbody>
          </table>
          <p className={ui.meta}>
            API {result.report.version} · {result.report.environment} · checked {checkedAt}
          </p>
        </>
      ) : (
        <>
          <p className={ui.summary}>The web server could not reach the Pulse API</p>
          <p className={ui.meta}>
            Start the full stack with <code>docker compose up --build --wait</code> · checked{" "}
            {checkedAt}
          </p>
        </>
      )}
    </section>
  );
}

function EventLogs({ datasets }: { datasets: ApiResult<DatasetSummary[]> }) {
  return (
    <section className={ui.section} aria-labelledby="event-logs">
      <div className={ui.sectionHead}>
        <h2 id="event-logs">Event logs</h2>
        <Link href="/import" className={ui.button}>
          Import event log
        </Link>
      </div>
      {datasets.kind !== "ok" ? (
        <p className={ui.summary}>Event logs cannot be listed while the API is unavailable</p>
      ) : datasets.data.length === 0 ? (
        <>
          <p className={ui.summary}>No event logs yet</p>
          <p className={ui.body}>
            Import a CSV, JSON or XES file to start. Pulse shows no process metrics until there
            are events to compute them from, and every number it shows traces back to those
            events.
          </p>
        </>
      ) : (
        <div className={ui.tableWrap}>
          <table className={ui.table}>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col" className={ui.numeric}>
                  Events
                </th>
                <th scope="col" className={ui.numeric}>
                  Cases
                </th>
                <th scope="col" className={ui.numeric}>
                  Activities
                </th>
                <th scope="col">Time span</th>
                <th scope="col">Source</th>
              </tr>
            </thead>
            <tbody>
              {datasets.data.map((dataset) => (
                <tr key={dataset.id}>
                  <th scope="row">
                    <Link href={`/datasets/${dataset.id}`}>{dataset.name}</Link>{" "}
                    <span className={ui.meta}>v{dataset.version}</span>
                  </th>
                  <td className={ui.numeric}>{count(dataset.event_count)}</td>
                  <td className={ui.numeric}>{count(dataset.case_count)}</td>
                  <td className={ui.numeric}>{count(dataset.activity_count)}</td>
                  <td className={ui.mono}>
                    {instant(dataset.earliest_timestamp)}
                    <br />
                    {instant(dataset.latest_timestamp)}
                  </td>
                  <td className={ui.mono}>
                    {dataset.source.filename} · {dataset.source.format.toUpperCase()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function RecentImports({ jobs }: { jobs: ApiResult<IngestionJob[]> }) {
  if (jobs.kind !== "ok" || jobs.data.length === 0) return null;
  return (
    <section className={ui.section} aria-labelledby="recent-imports">
      <div className={ui.sectionHead}>
        <h2 id="recent-imports">Recent imports</h2>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table}>
          <thead>
            <tr>
              <th scope="col">Import</th>
              <th scope="col">State</th>
              <th scope="col">Started</th>
            </tr>
          </thead>
          <tbody>
            {jobs.data.map((job) => (
              <tr key={job.id}>
                <th scope="row">
                  <Link href={`/ingestions/${job.id}`}>{job.dataset_name}</Link>{" "}
                  <span className={ui.meta}>{job.source.filename}</span>
                </th>
                <td>
                  <JobState status={job.status} />
                </td>
                <td className={ui.mono}>{instant(job.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default async function HomePage() {
  const [readiness, datasets, jobs] = await Promise.all([
    getReadiness(),
    apiGet<DatasetSummary[]>("/api/v1/datasets"),
    apiGet<IngestionJob[]>("/api/v1/ingestions?limit=5"),
  ]);
  return (
    <div className={ui.stack}>
      <h1 className={ui.visuallyHidden}>Pulse overview</h1>
      <SystemStatus result={readiness} />
      <EventLogs datasets={datasets} />
      <RecentImports jobs={jobs} />
    </div>
  );
}
