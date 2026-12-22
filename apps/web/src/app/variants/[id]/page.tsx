import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { everyActivity } from "@/components/variants/activities";
import { GroupSimilar } from "@/components/variants/GroupSimilar";
import { RankingView } from "@/components/variants/RankingView";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type DatasetDetail, type VariantClustering, type VariantClusteringPage, type VariantGrouping } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { casesHref, NO_FILTER, type Query, readFilter } from "@/lib/variants";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Variants" };

export default async function VariantsPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  const { filter, unreadable } = readFilter(await searchParams);
  const found = await apiGet<VariantGrouping>(`/api/v1/variant-groupings/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The variants cannot be shown while the API is unavailable</p>;
  }
  const grouping = found.data;
  const [dataset, activities, clusterings] = await Promise.all([
    apiGet<DatasetDetail>(`/api/v1/datasets/${grouping.dataset_id}`),
    everyActivity(id),
    apiGet<VariantClusteringPage>(`/api/v1/variant-groupings/${encodeURIComponent(id)}/clusterings?limit=1`),
  ]);
  // Anything but a list counts as not loaded, never as "none yet".
  const grouped =
    clusterings.kind === "ok" && Array.isArray(clusterings.data.items) ? clusterings.data.items : null;
  const newestId = grouped?.[0]?.id ?? null;
  // Only the clustering itself says whether this version of the code made it.
  const newest = newestId ? await apiGet<VariantClustering>(`/api/v1/variant-clusterings/${newestId}`) : null;
  const current = newest?.kind === "ok" ? newest.data.current : null;
  if (dataset.kind === "not_found") notFound();
  const datasetName = dataset.kind === "ok" ? `${dataset.data.name} v${dataset.data.version}` : "the dataset";

  const otherEvents = grouping.other_events.reduce((sum, item) => sum + item.events, 0);
  const without = grouping.cases - grouping.cases_with_steps;
  const neverCompleted = activities?.filter((activity) => activity.steps === 0) ?? [];

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="variants-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="variants-title" className={ui.pageTitle}>
            Variants
          </h1>
          <Link href={`/datasets/${grouping.dataset_id}`}>{datasetName}</Link>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Variants</dt>
            <dd>{count(grouping.variants)}</dd>
          </div>
          <div>
            <dt>Cases with a completed activity</dt>
            <dd>
              <Link href={casesHref(id, NO_FILTER, { without_steps: "false" })}>
                {count(grouping.cases_with_steps)}
              </Link>
            </dd>
          </div>
          <div>
            <dt>Cases in all</dt>
            <dd>
              <Link href={casesHref(id, NO_FILTER)}>{count(grouping.cases)}</Link>
            </dd>
          </div>
        </dl>
        <p>
          <Link href={`/variants/${id}/compare`}>Compare two filters</Link>
        </p>
        <GroupSimilar
          groupingId={id}
          clusteringId={current ? newestId : null}
          earlierId={current === false ? newestId : null}
          uncheckedId={current === null ? newestId : null}
          unknown={grouped === null}
        />
      </section>

      <section className={ui.section} aria-labelledby="counts-title">
        <div className={ui.sectionHead}>
          <h2 id="counts-title">What counts</h2>
        </div>
        <p className={ui.body}>A step is a completed activity, in the order of the source file</p>
        <ul className={styles.lines}>
          {otherEvents > 0 ? (
            <li>
              <Link href={casesHref(id, NO_FILTER, { with_other_events: "true" })}>
                {counted(otherEvents, "event")} in {counted(grouping.cases_with_other_events, "case")}
              </Link>{" "}
              {otherEvents === 1 ? "is not a step" : "are not steps"}:{" "}
              {grouping.other_events.map((item) => `${count(item.events)} ${item.lifecycle}`).join(", ")}
            </li>
          ) : null}
          {without > 0 ? (
            <li>
              <Link href={casesHref(id, NO_FILTER, { without_steps: "true" })}>{counted(without, "case")}</Link>{" "}
              {without === 1 ? "has no completed activity and belongs" : "have no completed activity and belong"} to
              no variant
            </li>
          ) : null}
          {grouping.activities_never_completed > 0 ? (
            <li>
              {activities
                ? `Never completed: ${neverCompleted.map((activity) => activity.activity).join(", ")}`
                : `${counted(grouping.activities_never_completed, "activity", "activities")} never completed; their names could not be loaded`}
            </li>
          ) : null}
          {grouping.order_dependent_cases > 0 ? (
            <li>
              <Link href={casesHref(id, NO_FILTER, { order_dependent: "true" })}>
                {counted(grouping.order_dependent_cases, "case")}
              </Link>{" "}
              {grouping.order_dependent_cases === 1 ? "has" : "have"} different activities at the same instant.
              Another order in the source file could put {grouping.order_dependent_cases === 1 ? "it" : "them"} in
              another variant
            </li>
          ) : null}
        </ul>
      </section>

      <RankingView
        groupingId={id}
        filter={filter}
        unreadable={unreadable}
        activities={(activities ?? []).filter((activity) => activity.steps > 0).map((activity) => activity.activity)}
        activitiesFailed={activities === null}
      />
    </div>
  );
}
