"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { type CaseFilter, filterParams, NO_FILTER, withQuery } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { FilterForm } from "./FilterForm";
import { Ranking } from "./Ranking";

/** The filter and the ranking it selects. The address is the only place that holds the filter. */
export function RankingView({
  groupingId,
  filter,
  unreadable,
  activities,
  activitiesFailed,
}: {
  groupingId: string;
  filter: CaseFilter;
  /** Controls whose values in the address cannot be read: nothing is loaded then. */
  unreadable: string[];
  activities: string[];
  activitiesFailed: boolean;
}) {
  const router = useRouter();
  const heading = useRef<HTMLHeadingElement>(null);
  const [status, setStatus] = useState("");
  const apply = (next: CaseFilter) =>
    router.push(withQuery(`/variants/${groupingId}`, filterParams(next)), { scroll: false });
  return (
    <>
      <section className={ui.section} aria-labelledby="filter-title">
        <div className={ui.sectionHead}>
          <h2 id="filter-title">Filter</h2>
        </div>
        <FilterForm
          filter={filter}
          unreadable={unreadable}
          activities={activities}
          activitiesFailed={activitiesFailed}
          onApply={apply}
        />
      </section>
      <section className={ui.section} aria-labelledby="ranking-title">
        <div className={ui.sectionHead}>
          <h2 id="ranking-title" ref={heading} tabIndex={-1}>
            Ranking
          </h2>
        </div>
        <p role="status" className={ui.visuallyHidden}>
          {unreadable.length > 0 ? "" : status}
        </p>
        {unreadable.length > 0 ? (
          <div className={ui.notice} role="alert">
            <p>
              The filter in this address cannot be read. Correct {unreadable.join(" and ")} and apply the filter
            </p>
          </div>
        ) : (
          <Ranking
            key={filterParams(filter).toString()}
            groupingId={groupingId}
            filter={filter}
            onStatus={setStatus}
            onClear={() => {
              // The button goes away with the filter: the focus moves to what it changed.
              heading.current?.focus();
              apply(NO_FILTER);
            }}
          />
        )}
      </section>
    </>
  );
}
