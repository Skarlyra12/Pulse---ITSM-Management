import { type ComponentCheck, getReadiness, type ReadinessReport } from "@/lib/api";

import styles from "./page.module.css";

// Readiness is live state: render on every request, never from a build-time cache.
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
        <span className={passed ? styles.pass : styles.fail}>
          <span className={styles.marker} aria-hidden="true" />
          {passed ? "Passing" : "Failing"}
        </span>
      </td>
      <td className={styles.numeric}>{formatMs(check.duration_ms)} ms</td>
      <td className={styles.detail}>{check.detail ?? ""}</td>
    </tr>
  );
}

function Summary({ report }: { report: ReadinessReport }) {
  const failing = report.checks.filter((check) => check.status !== "pass").length;
  const slowest = Math.max(0, ...report.checks.map((check) => check.duration_ms));
  if (failing === 0) {
    return (
      <p className={styles.summary}>
        All {report.checks.length} dependency checks passed. The slowest took {formatMs(slowest)}{" "}
        ms.
      </p>
    );
  }
  return (
    <p className={styles.summary}>
      {failing} of {report.checks.length} dependency checks failed. This instance should not
      receive traffic until they pass.
    </p>
  );
}

function SystemStatus({ result }: { result: Awaited<ReturnType<typeof getReadiness>> }) {
  const checkedAt = `${new Date().toISOString().slice(11, 19)} UTC`;
  return (
    <section className={styles.section} aria-labelledby="system-status">
      <div className={styles.sectionHead}>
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
          <p className={styles.meta}>
            API {result.report.version} · {result.report.environment} · checked {checkedAt}
          </p>
        </>
      ) : (
        <>
          <p className={styles.summary}>The web server could not reach the Pulse API</p>
          <p className={styles.meta}>
            Start the full stack with <code>docker compose up --build --wait</code> · checked{" "}
            {checkedAt}
          </p>
        </>
      )}
    </section>
  );
}

export default async function HomePage() {
  const result = await getReadiness();
  return (
    <div className={styles.page}>
      <header className={styles.header}>
        {/* Three activities in sequence with a rework loop: a process map in miniature. */}
        <svg className={styles.mark} viewBox="0 0 48 32" aria-hidden="true">
          <path className={styles.markFlow} d="M12 12 H19 M29 12 H36" />
          <path className={styles.markLoop} d="M41 17 V24 H24 V17" />
          <rect x="2" y="7" width="10" height="10" />
          <rect x="19" y="7" width="10" height="10" />
          <rect x="36" y="7" width="10" height="10" />
        </svg>
        <div>
          <h1>Pulse</h1>
          <p className={styles.tagline}>Discover how work actually flows.</p>
        </div>
      </header>

      <main className={styles.main}>
        <SystemStatus result={result} />

        <section className={styles.section} aria-labelledby="event-logs">
          <div className={styles.sectionHead}>
            <h2 id="event-logs">Event logs</h2>
          </div>
          <p className={styles.summary}>No event logs yet</p>
          <p className={styles.body}>
            Importing CSV and XES event logs is the next milestone. Pulse shows no process
            metrics until there are events to compute them from, and every metric it shows
            will trace back to those events.
          </p>
        </section>
      </main>

      <footer className={styles.footer}>Open source under AGPL-3.0-or-later</footer>
    </div>
  );
}
