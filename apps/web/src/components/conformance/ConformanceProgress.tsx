"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { ConformanceState } from "@/components/JobState";
import type { ConformanceJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { modelHref, resultHref } from "@/lib/conformance";
import { count, instant } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<ConformanceJob["status"]>(["completed", "failed"]);
const STAGES: [keyof NonNullable<ConformanceJob["timings"]>, string][] = [
  ["retrieval_ms", "read"],
  ["model_ms", "built the model"],
  ["forms_ms", "grouped"],
  ["checks_ms", "checked"],
  ["alignments_ms", "explained"],
  ["verification_ms", "verified"],
  ["serialization_ms", "serialized"],
  ["persistence_ms", "stored"],
];

export function ConformanceProgress({ initial }: { initial: ConformanceJob }) {
  const [job, setJob] = useState(initial);
  const [pollFailed, setPollFailed] = useState(false);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status) || gone) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<ConformanceJob>(`/api/v1/conformance-jobs/${job.id}`));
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

  // A failed job does not keep its model: ask whether it is still there before linking to it.
  const [found, setFound] = useState<boolean | null>(null);
  const failed = job.status === "failed";
  const saidGone = job.error?.code === "model_not_found";
  useEffect(() => {
    if (!failed || saidGone) return;
    let cancelled = false;
    void (async () => {
      // Any failure but 404 says nothing about the model: no link and no sentence.
      let exists: boolean | null = true;
      try {
        await callApi<unknown>(`/api/v1/reference-models/${job.model_id}`);
      } catch (problem) {
        exists = problem instanceof ApiProblem && problem.status === 404 ? false : null;
      }
      if (!cancelled) setFound(exists);
    })();
    return () => {
      cancelled = true;
    };
  }, [failed, saidGone, job.model_id]);

  const stages = STAGES.flatMap(([key, label]) => {
    const value = job.timings?.[key];
    return value === null || value === undefined ? [] : [`${label} ${count(value)} ms`];
  });
  const modelGone = saidGone || found === false;
  const linked = !modelGone && (!failed || found === true);
  return (
    <section className={ui.section} aria-labelledby="job-title">
      <p>
        <Link href={`/datasets/${job.dataset_id}`}>Back to the dataset</Link>
      </p>
      <div className={`${ui.sectionHead} ${styles.head}`}>
        <h1 id="job-title" className={ui.pageTitle}>
          Conformance check
        </h1>
        <span aria-live="polite">
          <ConformanceState status={job.status} />
        </span>
      </div>
      <p className={`${ui.meta} ${styles.wrap}`}>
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
            <strong>The job failed</strong> ·{" "}
            {saidGone ? "The model of this check no longer exists" : job.error.detail}
          </p>
          {modelGone && !saidGone ? <p>The model of this check no longer exists</p> : null}
          <p className={ui.meta}>Code {job.error.code}</p>
        </div>
      ) : null}
      {job.status === "completed" && job.outcome_id ? (
        <>
          {stages.length ? <p className={ui.meta}>{stages.join(" · ")}</p> : null}
          <div className={ui.actions}>
            <Link href={resultHref(job.outcome_id)} className={ui.buttonPrimary}>
              Open the result
            </Link>
          </div>
        </>
      ) : null}
      {linked ? (
        <div className={ui.actions}>
          <Link href={modelHref(job.model_id)}>The model of this check</Link>
        </div>
      ) : null}
    </section>
  );
}
