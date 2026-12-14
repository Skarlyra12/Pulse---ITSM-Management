"use client";

import { useEffect, useState } from "react";

import { ApiProblem, callApi } from "./client";

type Page<T> = { items: T[]; next_cursor: string | null };
type Loaded<T> = { key: string | null; items: T[]; next: string | null; error: string | null };

/**
 * Keyset pages from a list endpoint, appended as the reader asks for more. Results are
 * stored with the request they answer, so a stale response never shows.
 */
export function usePaged<T>(path: string, pageSize: number) {
  const [after, setAfter] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Loaded<T>>({ key: null, items: [], next: null, error: null });
  const key = `${path}|${after ?? ""}`;

  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({ limit: String(pageSize) });
    if (after) params.set("cursor", after);
    const separator = path.includes("?") ? "&" : "?";
    callApi<Page<T>>(`${path}${separator}${params}`)
      .then((page) => {
        if (cancelled) return;
        setLoaded((previous) => ({
          key,
          items: after ? [...previous.items, ...page.items] : page.items,
          next: page.next_cursor,
          error: null,
        }));
      })
      .catch((problem: unknown) => {
        if (cancelled) return;
        const message = problem instanceof ApiProblem ? problem.message : "This list could not be loaded.";
        setLoaded((previous) => ({ ...previous, key, error: message }));
      });
    return () => {
      cancelled = true;
    };
  }, [path, after, pageSize, key]);

  return {
    items: loaded.items,
    next: loaded.next,
    error: loaded.error,
    loading: loaded.key !== key,
    loadMore: () => {
      if (loaded.next) setAfter(loaded.next);
    },
  };
}
