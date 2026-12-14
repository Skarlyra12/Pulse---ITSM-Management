"use client";

import Link from "next/link";

import { ActivityName } from "@/components/ActivityName";
import { PagedFooter } from "@/components/PagedFooter";
import type { Transition } from "@/lib/api";
import { count } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";

import ui from "../../ui.module.css";

const PAGE_SIZE = 50;

export function TransitionsTable({ modelId }: { modelId: string }) {
  const page = usePaged<Transition>(`/api/v1/models/${modelId}/transitions`, PAGE_SIZE);
  return (
    <section className={ui.section} aria-labelledby="transitions">
      <div className={ui.sectionHead}>
        <h2 id="transitions">Transitions</h2>
        <span className={ui.meta}>most frequent first · open one for its event pairs</span>
      </div>
      <div className={ui.tableWrap}>
        <table className={ui.table} aria-busy={page.loading}>
          <thead>
            <tr>
              <th scope="col">From</th>
              <th scope="col">To</th>
              <th scope="col" className={ui.numeric}>
                Times
              </th>
              <th scope="col" className={ui.numeric}>
                Cases
              </th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((transition) => (
              <tr key={transition.id}>
                <th scope="row">
                  <Link href={`/models/${modelId}/transitions/${transition.id}`}>
                    <ActivityName
                      activity={transition.source.activity}
                      lifecycle={transition.source.lifecycle}
                    />
                  </Link>
                </th>
                <td>
                  <ActivityName
                    activity={transition.target.activity}
                    lifecycle={transition.target.lifecycle}
                  />
                </td>
                <td className={ui.numeric}>{count(transition.occurrences)}</td>
                <td className={ui.numeric}>{count(transition.cases)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="transitions"
      />
    </section>
  );
}
