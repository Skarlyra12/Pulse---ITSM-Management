"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AnalyticsState } from "@/components/JobState";
import { completionPolicy } from "@/components/analytics/text";
import type { AnalyticsJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count, instant } from "@/lib/format";

import ui from "../../ui.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<AnalyticsJob["status"]>(["completed", "failed"]);
const STAGES: [string, string][] = [
  ["retrieval_ms", "read"],
  ["ordering_ms", "ordered"],
  ["computation_ms", "observed"],
  ["aggregation_ms", "aggregated"],
  ["serialization_ms", "serialized"],
  ["persistence_ms", "stored"],
];

export function AnalyticsProgress({ initial }: { initial: AnalyticsJob }) {
  const [job, setJob] = useState(initial);
  const [pollFailed, setPollFailed] = useState(false);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status) || gone) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<AnalyticsJob>(`/api/v1/analytics-jobs/${job.id}`));
        setPollFailed(false);
      } catch (problem) {
        if (problem instanceof ApiProblem && problem.status === 404) {
          setGone(true);
          return;
        }
        setPollFailed(true);
        setJob((current) => ({ ...current }));
      }
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [job, gone]);

  const timings = job.timings ?? {};
  const stages = STAGES.filter(([key]) => key in timings).map(([key, label]) => `${label} ${count(timings[key] ?? 0)} ms`);
  return (
    <section className={ui.section} aria-labelledby="job-title">
      <div className={ui.sectionHead}>
        <h1 id="job-title" className={ui.pageTitle}>
          Performance analytics
        </h1>
        <span aria-live="polite">
          <AnalyticsState status={job.status} />
        </span>
      </div>
      <p className={ui.meta}>
        {completionPolicy(job.config)} · {job.algorithm} {job.algorithm_version} · attempt {job.attempts} · requested{" "}
        {instant(job.created_at)}
      </p>
      {pollFailed ? <p className={ui.meta}>Lost contact with the API; retrying</p> : null}
      {gone ? (
        <div className={ui.notice} role="alert">
          <p>This job no longer exists: its dataset was deleted</p>
        </div>
      ) : null}
      {job.status === "failed" && job.error ? (
        <div className={ui.notice} role="alert">
          <p>
            <strong>Analytics failed</strong> · {job.error.detail}
          </p>
          <p className={ui.meta}>Code {job.error.code}</p>
        </div>
      ) : null}
      {job.status === "completed" && job.result_id ? (
        <>
          {stages.length ? <p className={ui.meta}>{stages.join(" · ")}</p> : null}
          <div className={ui.actions}>
            <Link href={`/analytics/${job.result_id}`} className={ui.buttonPrimary}>
              Open the result
            </Link>
          </div>
        </>
      ) : null}
      <div className={ui.actions}>
        <Link href={`/models/${job.model_id}/analytics`}>Back to the model&apos;s analytics</Link>
      </div>
    </section>
  );
}
