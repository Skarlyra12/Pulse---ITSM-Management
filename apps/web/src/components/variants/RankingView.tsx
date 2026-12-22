"use client";

import { useRouter } from "next/navigation";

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
  const apply = (next: CaseFilter) =>
    router.push(withQuery(`/variants/${groupingId}`, filterParams(next)), { scroll: false });
  return (
    <>
      <section className={ui.section} aria-labelledby="filter-title">
        <h2 id="filter-title">Filter</h2>
        <FilterForm filter={filter} activities={activities} activitiesFailed={activitiesFailed} onApply={apply} />
      </section>
      <section className={ui.section} aria-labelledby="ranking-title">
        <h2 id="ranking-title">Ranking</h2>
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
            onClear={() => apply(NO_FILTER)}
          />
        )}
      </section>
    </>
  );
}
