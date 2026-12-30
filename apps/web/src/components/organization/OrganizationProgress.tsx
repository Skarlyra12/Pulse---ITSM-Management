"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { OrganizationState } from "@/components/JobState";
import type { OrganizationJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count, instant } from "@/lib/format";
import { analysisHref, ruleHref, slaHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<OrganizationJob["status"]>(["completed", "failed"]);
const STAGES: [keyof NonNullable<OrganizationJob["timings"]>, string][] = [
  ["retrieval_ms", "read"],
  ["analysis_ms", "analysed"],
  ["rule_ms", "read the rule"],
  ["evaluation_ms", "evaluated"],
  ["verification_ms", "verified"],
  ["serialization_ms", "serialized"],
  ["persistence_ms", "stored"],
];
const RULE_GONE = "The rule of this evaluation no longer exists";

export function OrganizationProgress({ initial }: { initial: OrganizationJob }) {
  const [job, setJob] = useState(initial);
  const [pollFailed, setPollFailed] = useState(false);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status) || gone) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<OrganizationJob>(`/api/v1/organization-jobs/${job.id}`));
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

  // A failed job does not keep its rule: ask whether it is still there before linking to it.
  const [found, setFound] = useState<boolean | null>(null);
  const failed = job.status === "failed";
  const saidGone = job.error?.code === "rule_not_found";
  useEffect(() => {
    if (!failed || saidGone || !job.rule_id) return;
    let cancelled = false;
    void (async () => {
      // Any failure but 404 says nothing about the rule: no link and no sentence.
      let exists: boolean | null = true;
      try {
        await callApi<unknown>(`/api/v1/sla-rules/${job.rule_id}`);
      } catch (problem) {
        exists = problem instanceof ApiProblem && problem.status === 404 ? false : null;
      }
      if (!cancelled) setFound(exists);
    })();
    return () => {
      cancelled = true;
    };
  }, [failed, saidGone, job.rule_id]);

  const stages = STAGES.flatMap(([key, label]) => {
    const value = job.timings?.[key];
    return value === null || value === undefined ? [] : [`${label} ${count(value)} ms`];
  });
  const evaluation = job.kind === "sla";
  const ruleGone = saidGone || found === false;
  const linked = job.rule_id !== null && !ruleGone && (!failed || found === true);
  const result = job.outcome_id ? (evaluation ? slaHref : analysisHref)(job.outcome_id) : null;
  return (
    <section className={ui.section} aria-labelledby="job-title">
      <p>
        <Link href={`/datasets/${job.dataset_id}`}>Back to the dataset</Link>
      </p>
      <div className={`${ui.sectionHead} ${styles.head}`}>
        <h1 id="job-title" className={ui.pageTitle}>
          {evaluation ? "SLA evaluation" : "Resource analysis"}
        </h1>
        <span aria-live="polite">
          <OrganizationState status={job.status} kind={job.kind} />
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
      {failed && job.error ? (
        <div className={ui.notice} role="alert">
          <p>
            <strong>The job failed</strong> · {saidGone ? RULE_GONE : job.error.detail}
          </p>
          {ruleGone && !saidGone ? <p>{RULE_GONE}</p> : null}
          <p className={ui.meta}>Code {job.error.code}</p>
        </div>
      ) : null}
      {job.status === "completed" && result ? (
        <>
          {stages.length ? <p className={ui.meta}>{stages.join(" · ")}</p> : null}
          <div className={ui.actions}>
            <Link href={result} className={ui.buttonPrimary}>
              Open the result
            </Link>
          </div>
        </>
      ) : null}
      {linked ? (
        <div className={ui.actions}>
          <Link href={ruleHref(job.rule_id!)}>The rule of this evaluation</Link>
        </div>
      ) : null}
    </section>
  );
}
