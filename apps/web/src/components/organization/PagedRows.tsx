"use client";

import type { ReactNode } from "react";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";

/**
 * A list of the API as a table, with its failure and its empty state. A list whose first page
 * failed says so and is never shown as an empty one.
 */
export function PagedRows<T>({
  path,
  size,
  noun,
  what,
  label,
  head,
  row,
  rowKey,
  above,
}: {
  path: string;
  size: number;
  /** "cases": the word of the footer, "No cases" included. */
  noun: string;
  /** "The cases": the subject of a failure. */
  what: string;
  label: string;
  head: ReactNode;
  row: (item: T) => ReactNode;
  rowKey: (item: T) => string;
  /** Stands directly above the table, and above its failure: the notice of pseudonyms. */
  above?: ReactNode;
}) {
  const page = usePaged<T>(path, size);
  if (page.error && page.items.length === 0) {
    return (
      <>
        {above}
        <ListFailure what={what} error={page.error} loading={page.loading} onRetry={page.loadMore} />
      </>
    );
  }
  return (
    <>
      {above}
      {page.items.length > 0 ? (
        <ScrollTable label={label}>
          <table className={ui.table} aria-busy={page.loading}>
            <thead>
              <tr>{head}</tr>
            </thead>
            <tbody>
              {page.items.map((item) => (
                <tr key={rowKey(item)}>{row(item)}</tr>
              ))}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={size}
        onMore={page.loadMore}
        noun={noun}
      />
    </>
  );
}
