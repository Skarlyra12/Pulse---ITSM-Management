"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { projectionLabel } from "@/components/ActivityName";
import { DiscoveryState } from "@/components/JobState";
import type { DiscoveryJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { count, instant } from "@/lib/format";

import ui from "../../ui.module.css";

const POLL_MS = 1000;
const FINISHED = new Set<DiscoveryJob["status"]>(["completed", "failed"]);
const STAGES: [string, string][] = [
  ["retrieval_ms", "read"],
  ["ordering_ms", "ordered"],
  ["algorithm_ms", "discovered"],
  ["serialization_ms", "serialized"],
  ["persistence_ms", "stored"],
];

function Timings({ timings }: { timings: Record<string, number> }) {
  const parts = STAGES.filter(([key]) => key in timings).map(
    ([key, label]) => `${label} ${count(timings[key] ?? 0)} ms`,
  );
  return parts.length ? <p className={ui.meta}>{parts.join(" · ")}</p> : null;
}

export function DiscoveryProgress({ initial }: { initial: DiscoveryJob }) {
  const [job, setJob] = useState(initial);
  const [pollFailed, setPollFailed] = useState(false);
  const [gone, setGone] = useState(false);

  useEffect(() => {
    if (FINISHED.has(job.status) || gone) return;
    const timer = setTimeout(async () => {
      try {
        setJob(await callApi<DiscoveryJob>(`/api/v1/discoveries/${job.id}`));
        setPollFailed(false);
      } catch (problem) {
        if (problem instanceof ApiProblem && problem.status === 404) {
          setGone(true); // deleted with its dataset: nothing left to wait for
          return;
        }
        setPollFailed(true);
        setJob((current) => ({ ...current })); // schedule another attempt
      }
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [job, gone]);

  return (
    <section className={ui.section} aria-labelledby="discovery-title">
      <div className={ui.sectionHead}>
        <h1 id="discovery-title" className={ui.pageTitle}>
          Directly-follows graph
        </h1>
        <span data-testid="discovery-state" aria-live="polite">
          <DiscoveryState status={job.status} />
        </span>
      </div>
      <p className={ui.meta}>
        Nodes: {projectionLabel(job.config)} · {job.algorithm} {job.algorithm_version} · attempt{" "}
        {job.attempts} · requested {instant(job.created_at)}
      </p>
      {pollFailed ? <p className={ui.meta}>Lost contact with the API; retrying</p> : null}
      {gone ? (
        <div className={ui.notice} role="alert">
          <p>This discovery no longer exists: its dataset was deleted</p>
        </div>
      ) : null}
      {job.status === "failed" && job.error ? (
        <div className={ui.notice} role="alert">
          <p>
            <strong>Discovery failed</strong> · {job.error.detail}
          </p>
          <p className={ui.meta}>Code {job.error.code}</p>
        </div>
      ) : null}
      {job.status === "completed" && job.model_id ? (
        <>
          {job.timings ? <Timings timings={job.timings} /> : null}
          <div className={ui.actions}>
            <Link href={`/models/${job.model_id}/explore`} className={ui.buttonPrimary}>
              Explore the graph
            </Link>
            <Link href={`/models/${job.model_id}`}>Open the model</Link>
          </div>
        </>
      ) : null}
      {gone ? null : (
        <div className={ui.actions}>
          <Link href={`/datasets/${job.dataset_id}`}>Back to the dataset</Link>
        </div>
      )}
    </section>
  );
}
