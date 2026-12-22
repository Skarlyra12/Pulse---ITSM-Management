"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";

import type { VariantJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";

import ui from "../../app/ui.module.css";

/** The way to "Similar variants": a link when they are grouped already, otherwise the request. */
export function GroupSimilar({
  groupingId,
  clusteringId,
  earlierId = null,
  uncheckedId = null,
  unknown,
}: {
  groupingId: string;
  /** The newest clustering when this version of the code made it, otherwise null. */
  clusteringId: string | null;
  /** The newest clustering when an earlier version made it. */
  earlierId?: string | null;
  /** The newest clustering when it did not load, so that its version is not known. */
  uncheckedId?: string | null;
  /** The list of clusterings did not load. */
  unknown: boolean;
}) {
  const id = useId();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (clusteringId) return <Link href={`/variant-clusterings/${clusteringId}`}>Similar variants</Link>;

  if (uncheckedId) {
    return (
      <>
        <div className={ui.actions}>
          <Link href={`/variant-clusterings/${uncheckedId}`}>Similar variants</Link>
        </div>
        <p className={ui.meta}>Whether this version of the code made this result could not be loaded</p>
      </>
    );
  }

  async function request() {
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<VariantJob>(`/api/v1/variant-groupings/${groupingId}/clusterings`, {
        method: "POST",
      });
      router.push(
        job.status === "completed" && job.outcome_id
          ? `/variant-clusterings/${job.outcome_id}`
          : `/variant-jobs/${job.id}`,
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError("This demo shows prepared results only");
      else setError(problem.message);
      setBusy(false);
    }
  }

  return (
    <>
      {unknown ? (
        <p className={ui.meta}>Whether these variants are already grouped could not be loaded</p>
      ) : null}
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.button}
          disabled={busy}
          onClick={request}
          aria-describedby={error ? `${id}-refused` : undefined}
        >
          Group similar variants
        </button>
        {earlierId ? (
          <Link href={`/variant-clusterings/${earlierId}`}>Similar variants from an earlier version</Link>
        ) : null}
      </div>
      {error ? (
        <div id={`${id}-refused`} className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </>
  );
}
