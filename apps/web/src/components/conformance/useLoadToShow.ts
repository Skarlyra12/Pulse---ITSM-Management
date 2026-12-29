"use client";

import { useEffect } from "react";

type Paged = { next: string | null; loading: boolean; error: string | null; loadMore: () => void };

/**
 * For a list that holds back its open instant: when nothing of what has loaded can be shown
 * (one instant longer than a page), the next page is asked for without a press. Returns
 * whether that is so, and the list is then still loading.
 */
export function useLoadToShow({ next, loading, error, loadMore }: Paged, shown: number): boolean {
  const unfinished = shown === 0 && next !== null && !error;
  useEffect(() => {
    if (unfinished && !loading) loadMore();
  });
  return unfinished;
}
