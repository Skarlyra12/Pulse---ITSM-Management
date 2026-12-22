import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ClusterGroups } from "@/components/variants/ClusterGroups";
import {
  guaranteeSentence,
  readThreshold,
  REASONS,
  ruleSentence,
  THRESHOLDS,
  unavailableSentence,
} from "@/components/variants/clusters";
import { ClusterScope } from "@/components/variants/ClusterScope";
import { LeftOut } from "@/components/variants/LeftOut";
import styles from "@/components/variants/variants.module.css";
import { apiGet, type VariantClusterPage, type VariantClustering, type VariantGrouping } from "@/lib/api";
import { counted, instant, shortHash } from "@/lib/format";
import { casesHref, NO_FILTER, type Query } from "@/lib/variants";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Similar variants" };

export default async function ClusteringPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<Query>;
}) {
  const { id } = await params;
  const threshold = readThreshold(await searchParams);
  const base = `/api/v1/variant-clusterings/${encodeURIComponent(id)}`;
  const found = await apiGet<VariantClustering>(base);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The similar variants cannot be shown while the API is unavailable</p>;
  }
  const clustering = found.data;
  const groupingId = clustering.grouping_id;
  const available = clustering.unavailable === null;
  // An address that cannot be read loads nothing below the choice of a threshold.
  const unreadable = available && threshold === null;
  const [grouping, head] = await Promise.all([
    apiGet<VariantGrouping>(`/api/v1/variant-groupings/${groupingId}`),
    available && threshold
      ? apiGet<VariantClusterPage>(`${base}/clusters?max_edits=${threshold}&limit=1`)
      : null,
  ]);
  if (grouping.kind === "not_found") notFound();
  const unproven = grouping.kind === "ok" ? grouping.data.order_dependent_cases : 0;
  // An order that is not known to be certain is not shown as proven.
  const recorded = grouping.kind !== "ok" || unproven > 0;
  const shared = { groupingId, clusteringId: clustering.id, recorded };

  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="clustering-title">
        <div className={`${ui.sectionHead} ${styles.head}`}>
          <h1 id="clustering-title" className={ui.pageTitle}>
            Similar variants
          </h1>
          <Link href={`/variants/${groupingId}`}>Back to the variants</Link>
        </div>

        {clustering.unavailable ? (
          <p className={styles.lines}>{unavailableSentence(clustering.unavailable, clustering)}</p>
        ) : (
          <>
            {threshold ? <p className={styles.lines}>{ruleSentence(threshold)}</p> : null}
            <nav
              aria-label="Steps between a variant and the first of its group"
              aria-describedby={unreadable ? "threshold-unreadable" : undefined}
            >
              <ul className={styles.classes} role="list">
                {THRESHOLDS.map((value) => (
                  <li key={value}>
                    <Link
                      href={`/variant-clusterings/${clustering.id}?max_edits=${value}`}
                      aria-current={value === threshold ? "page" : undefined}
                      scroll={false}
                    >
                      {counted(value, "step")}
                    </Link>
                  </li>
                ))}
              </ul>
            </nav>
            {unreadable ? (
              <div id="threshold-unreadable" className={ui.notice} role="alert">
                <p>This address cannot be read. Correct the number of steps (max_edits): choose 1, 2 or 3 steps above</p>
              </div>
            ) : null}
            <p className={ui.hint}>
              Each choice groups the variants anew: a larger number does not only merge groups
            </p>
            {threshold ? <p className={styles.guarantee}>{guaranteeSentence(threshold)}</p> : null}
          </>
        )}

        {unreadable ? null : <ClusterScope clustering={clustering} />}

        {unproven > 0 ? (
          <p className={styles.lines}>
            <span>
              Steps and differences are as recorded.{" "}
              <Link href={casesHref(groupingId, NO_FILTER, { order_dependent: "true" })}>
                {counted(unproven, "case")}
              </Link>{" "}
              {unproven === 1 ? "has" : "have"} different activities at one instant, and another order in the source
              file could put {unproven === 1 ? "it" : "them"} in another variant
            </span>
          </p>
        ) : null}
        {grouping.kind === "unreachable" ? (
          <div className={ui.notice}>
            <p>Whether the recorded order of any case is uncertain could not be loaded</p>
          </div>
        ) : null}
        <p className={ui.meta}>
          {clustering.algorithm} {clustering.algorithm_version} · checksum {shortHash(clustering.checksum)} · grouped{" "}
          {instant(clustering.created_at)}
          {clustering.current ? "" : " · from an earlier version of this code"}
        </p>
      </section>

      {available && threshold ? (
        <section id="groups" className={ui.section} aria-labelledby="groups-title">
          <div className={ui.sectionHead}>
            <h2 id="groups-title">Groups</h2>
          </div>
          <p role="status">
            {head?.kind === "ok" ? `${counted(head.data.clusters, "group")} at ${counted(threshold, "step")}` : ""}
          </p>
          <ClusterGroups key={threshold} {...shared} threshold={threshold} />
        </section>
      ) : null}

      {REASONS.map((reason) =>
        !unreadable && clustering.scope[reason].variants > 0 ? (
          <LeftOut key={reason} {...shared} reason={reason} />
        ) : null,
      )}
    </div>
  );
}
