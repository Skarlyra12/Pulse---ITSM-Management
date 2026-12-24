"use client";

import Link from "next/link";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import { ListFailure } from "@/components/variants/ListFailure";
import type { ReferenceModelSummary } from "@/lib/api";
import { modelHref } from "@/lib/conformance";
import { count, instant } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

const PAGE_SIZE = 50;

export function ModelList() {
  const page = usePaged<ReferenceModelSummary>("/api/v1/reference-models", PAGE_SIZE);
  if (page.error && page.items.length === 0) {
    return (
      <ListFailure what="The reference models" error={page.error} loading={page.loading} onRetry={page.loadMore} />
    );
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ScrollTable label="Reference model rows">
          <table className={ui.table} aria-busy={page.loading}>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col" className={ui.numeric}>
                  Activities
                </th>
                <th scope="col" className={ui.numeric}>
                  Blocks
                </th>
                <th scope="col" className={ui.numeric}>
                  States
                </th>
                <th scope="col">Imported</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((model) => (
                <tr key={model.id}>
                  <th scope="row" className={styles.name}>
                    <Link href={modelHref(model.id)}>{model.name}</Link>
                  </th>
                  <td className={ui.numeric}>{count(model.activities)}</td>
                  <td className={ui.numeric}>{count(model.blocks)}</td>
                  <td className={ui.numeric}>{count(model.states)}</td>
                  <td className={`${ui.mono} ${ui.nowrap}`}>{instant(model.created_at)}</td>
                </tr>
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
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="reference models"
      />
    </>
  );
}
