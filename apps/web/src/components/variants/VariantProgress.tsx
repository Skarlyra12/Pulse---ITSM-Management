"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { VariantState } from "@/components/JobState";
import type { VariantJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count, instant } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./variants.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<VariantJob["status"]>(["completed", "failed"]);
const STAGES: [keyof NonNullable<VariantJob["timings"]>, string][] = [
  ["retrieval_ms", "read"],
  ["computation_ms", "computed"],
  ["verification_ms", "checked"],
  ["serialization_ms", "serialized"],
  ["persistence_ms", "stored"],
];

const KINDS: Record<VariantJob["kind"], { title: string; result: string }> = {
  grouping: { title: "Variants", result: "/variants/" },
  comparison: { title: "Comparison of variants", result: "/variant-comparisons/" },
  clustering: { title: "Similar variants", result: "/variant-clusterings/" },
};

export function VariantProgress({ initial }: { initial: VariantJob }) {
  const [job, setJob] = useState(initial);
  const [pollFailed, setPollFailed] = useState(false);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status) || gone) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<VariantJob>(`/api/v1/variant-jobs/${job.id}`));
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

  const kind = KINDS[job.kind];
  const stages = STAGES.flatMap(([key, label]) => {
    const value = job.timings?.[key];
    return value === null || value === undefined ? [] : [`${label} ${count(value)} ms`];
  });
  return (
    <section className={ui.section} aria-labelledby="job-title">
      <div className={`${ui.sectionHead} ${styles.head}`}>
        <h1 id="job-title" className={ui.pageTitle}>
          {kind.title}
        </h1>
        <span aria-live="polite">
          <VariantState status={job.status} kind={job.kind} />
        </span>
      </div>
      <p className={ui.meta}>
        {job.algorithm} {job.algorithm_version} · attempt {job.attempts} · requested {instant(job.created_at)}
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
            <strong>The job failed</strong> · {job.error.detail}
          </p>
          <p className={ui.meta}>Code {job.error.code}</p>
        </div>
      ) : null}
      {job.status === "completed" && job.outcome_id ? (
        <>
          {stages.length ? <p className={ui.meta}>{stages.join(" · ")}</p> : null}
          <div className={ui.actions}>
            <Link href={`${kind.result}${job.outcome_id}`} className={ui.buttonPrimary}>
              Open the result
            </Link>
          </div>
        </>
      ) : null}
      <div className={ui.actions}>
        {job.kind === "grouping" || !job.grouping_id ? (
          <Link href={`/datasets/${job.dataset_id}`}>Back to the dataset</Link>
        ) : (
          <Link href={`/variants/${job.grouping_id}`}>Back to the variants</Link>
        )}
      </div>
    </section>
  );
}
