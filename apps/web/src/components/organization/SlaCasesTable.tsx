"use client";

import Link from "next/link";

import type { SlaCase } from "@/lib/api";
import {
  cellSentences,
  elapsedWords,
  endWords,
  recordAt,
  verdictLabel,
} from "@/lib/organization";
import { eventsHref } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

export function SlaCasesTable({
  id,
  datasetId,
  query,
  within,
  activities,
}: {
  id: string;
  datasetId: string;
  query: string;
  within: number;
  activities: { start: string; end: string };
}) {
  return (
    <PagedRows<SlaCase>
      path={`/api/v1/sla-results/${id}/cases${query ? `?${query}` : ""}`}
      size={100}
      noun="cases"
      what="The cases"
      label="Case rows"
      rowKey={(item) => item.case_id}
      head={
        <>
          <th scope="col">Case</th>
          <th scope="col">Verdict</th>
          <th scope="col">Start</th>
          <th scope="col">End</th>
          <th scope="col">Elapsed</th>
        </>
      }
      row={(item) => {
        const events = eventsHref(datasetId, item.case_id);
        const linked = (words: string) => (words ? <Link href={events}>{words}</Link> : null);
        return (
          <>
            <th scope="row" className={`${ui.mono} ${styles.wrap}`}>
              <Link href={events}>{item.case_id}</Link>
            </th>
            <td className={styles.name}>
              {verdictLabel(item.verdict, item.detail)}
              {cellSentences(item, activities).map((sentence) => (
                <span key={sentence} className={ui.cellNote}>
                  {sentence}
                </span>
              ))}
            </td>
            <td>
              {item.start_record !== null && item.started_at !== null
                ? linked(recordAt(item.start_record, item.started_at))
                : null}
            </td>
            <td>{linked(endWords(item))}</td>
            <td>{elapsedWords(item, within)}</td>
          </>
        );
      }}
    />
  );
}
