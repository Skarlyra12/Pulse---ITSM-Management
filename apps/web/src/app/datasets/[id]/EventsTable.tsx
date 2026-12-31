"use client";

import { type FormEvent, useEffect, useId, useState } from "react";

import { PseudonymNotice } from "@/components/PseudonymNotice";
import { ScrollTable } from "@/components/ScrollTable";
import type { Schemas } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { instant } from "@/lib/format";

import ui from "../../ui.module.css";

type EventPage = Schemas["EventPage"];
type EventRecord = Schemas["EventRecord"];
type Query = { caseId: string; after: string | null };
type Loaded = { query: Query | null; events: EventRecord[]; next: string | null; error: string | null };

const PAGE_SIZE = 50;

function attributesText(attributes: EventRecord["attributes"]): string {
  if (!attributes) return "";
  return Object.entries(attributes)
    .map(([key, value]) => `${key}=${typeof value === "string" ? value : JSON.stringify(value)}`)
    .join("  ");
}

export function EventsTable({ datasetId, initialCase = "" }: { datasetId: string; initialCase?: string }) {
  const filterId = useId();
  const [caseFilter, setCaseFilter] = useState(initialCase);
  const [query, setQuery] = useState<Query>({ caseId: initialCase, after: null });
  const [loaded, setLoaded] = useState<Loaded>({ query: null, events: [], next: null, error: null });
  const loading = loaded.query !== query;

  // The query is the single source of truth; results are stored with the query they answer.
  useEffect(() => {
    let cancelled = false;
    const params = new URLSearchParams({ limit: String(PAGE_SIZE) });
    if (query.after) params.set("cursor", query.after);
    if (query.caseId) params.set("case_id", query.caseId);
    callApi<EventPage>(`/api/v1/datasets/${datasetId}/events?${params}`)
      .then((page) => {
        if (cancelled) return;
        setLoaded((previous) => ({
          query,
          events: query.after ? [...previous.events, ...page.items] : page.items,
          next: page.next_cursor,
          error: null,
        }));
      })
      .catch((problem: unknown) => {
        if (cancelled) return;
        const message =
          problem instanceof ApiProblem ? problem.message : "Events could not be loaded.";
        setLoaded((previous) => ({ ...previous, query, error: message }));
      });
    return () => {
      cancelled = true;
    };
  }, [datasetId, query]);

  function filter(event: FormEvent) {
    event.preventDefault();
    setQuery({ caseId: caseFilter.trim(), after: null });
  }

  const { events, next, error } = loaded;
  return (
    <section className={ui.section} aria-labelledby="events">
      <div className={ui.sectionHead}>
        <h2 id="events">Events</h2>
        <span className={ui.meta}>ordered by case, time, then source record</span>
      </div>
      <form className={ui.actions} onSubmit={filter} role="search">
        <label htmlFor={filterId} className={ui.label}>
          Case ID
        </label>
        <input
          id={filterId}
          className={ui.input}
          style={{ maxWidth: 240 }}
          value={caseFilter}
          onChange={(event) => setCaseFilter(event.target.value)}
          placeholder="All cases"
        />
        <button type="submit" className={ui.button}>
          Show
        </button>
      </form>
      {error ? (
        <div className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
      <PseudonymNotice />
      <ScrollTable label="Event rows">
        <table className={ui.table} aria-busy={loading}>
          <thead>
            <tr>
              <th scope="col">Case</th>
              <th scope="col">Activity</th>
              <th scope="col">Timestamp</th>
              <th scope="col">Resource</th>
              <th scope="col">Lifecycle</th>
              <th scope="col">Attributes</th>
              <th scope="col" className={ui.numeric}>
                Record
              </th>
            </tr>
          </thead>
          <tbody>
            {events.map((event) => (
              <tr key={event.event_id}>
                <td className={`${ui.mono} ${ui.nowrap}`}>{event.case_id}</td>
                <th scope="row">{event.activity}</th>
                <td className={`${ui.mono} ${ui.nowrap}`}>{instant(event.timestamp)}</td>
                <td>{event.resource ?? ""}</td>
                <td className={ui.mono}>{event.lifecycle ?? ""}</td>
                <td className={ui.mono}>{attributesText(event.attributes)}</td>
                <td className={ui.numeric}>{event.source_sequence}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollTable>
      {!loading && events.length === 0 && !error ? (
        <p className={ui.summary}>No events match</p>
      ) : null}
      <div className={ui.actions}>
        {next ? (
          <button
            type="button"
            className={ui.button}
            disabled={loading}
            onClick={() => setQuery({ caseId: query.caseId, after: next })}
          >
            Load {PAGE_SIZE} more
          </button>
        ) : null}
        <span className={ui.meta} aria-live="polite">
          {events.length} shown{next ? "" : events.length ? " · end of list" : ""}
        </span>
      </div>
    </section>
  );
}
