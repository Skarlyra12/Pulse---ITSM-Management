"use client";

import { useEffect, useState } from "react";

import type { VariantDifference } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";

import ui from "../../app/ui.module.css";
import { changeSentences } from "./clusters";
import { ListFailure } from "./ListFailure";
import styles from "./variants.module.css";

type Loaded = { attempt: number; difference: VariantDifference | null; error: string | null };

/** How a member differs from the first variant of its group. Fetched when it is shown. */
export function Difference({ groupingId, from, to }: { groupingId: string; from: number; to: number }) {
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<Loaded>({ attempt: -1, difference: null, error: null });

  useEffect(() => {
    let cancelled = false;
    callApi<VariantDifference>(`/api/v1/variant-groupings/${groupingId}/variants/${to}/difference?from=${from}`)
      .then((difference) => {
        if (!cancelled) setLoaded({ attempt, difference, error: null });
      })
      .catch((problem: unknown) => {
        if (cancelled) return;
        const error = problem instanceof ApiProblem ? problem.message : "The request could not be sent.";
        setLoaded({ attempt, difference: null, error });
      });
    return () => {
      cancelled = true;
    };
  }, [groupingId, from, to, attempt]);

  if (loaded.error) {
    return (
      <ListFailure
        what={`The difference of variant ${to}`}
        error={loaded.error}
        loading={loaded.attempt !== attempt}
        retryName={`Try again for variant ${to}`}
        onRetry={() => setAttempt((n) => n + 1)}
      />
    );
  }
  if (!loaded.difference) return <p className={ui.meta}>Loading the difference</p>;
  return (
    <ul className={styles.lines} role="list" aria-label={`Changes of variant ${to}`}>
      {changeSentences(loaded.difference.changes).map((sentence, index) => (
        <li key={index}>{sentence}</li>
      ))}
    </ul>
  );
}
