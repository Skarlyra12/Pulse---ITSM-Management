"use client";

import Link from "next/link";
import { useId, useState } from "react";

import { PagedFooter } from "@/components/PagedFooter";
import type { VariantCluster, VariantClusterMember } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";
import { casesHref, NO_FILTER } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { Difference } from "./Difference";
import { ListFailure } from "./ListFailure";
import { VariantLine } from "./VariantLine";
import styles from "./variants.module.css";

const GROUP_PAGE = 20;
const MEMBER_PAGE = 20;

type Props = { groupingId: string; clusteringId: string; threshold: number; recorded: boolean };

const variantHref = (groupingId: string, number: number) => `/variants/${groupingId}/variants/${number}`;

const caseLink = (groupingId: string, number: number, cases: number) => (
  <Link href={casesHref(groupingId, NO_FILTER, { variant: number })}>{counted(cases, "case")}</Link>
);

function Members({ groupingId, clusteringId, threshold, representative }: Props & { representative: number }) {
  const page = usePaged<VariantClusterMember>(
    `/api/v1/variant-clusterings/${clusteringId}/members?max_edits=${threshold}&representative=${representative}`,
    MEMBER_PAGE,
  );
  if (page.error && page.items.length === 0) {
    return (
      <ListFailure
        what={`The variants of the group of variant ${representative}`}
        error={page.error}
        loading={page.loading}
        onRetry={page.loadMore}
      />
    );
  }
  return (
    <>
      <p className={ui.meta}>Step numbers count the steps of variant {count(representative)}</p>
      {page.items.length > 0 ? (
        <ul className={styles.members} role="list" aria-label={`Variants in the group of variant ${representative}`}>
          {page.items.map(({ variant }) => (
            <li key={variant.number}>
              <p>
                <Link href={variantHref(groupingId, variant.number)}>Variant {count(variant.number)}</Link>
                {" · "}
                {caseLink(groupingId, variant.number, variant.cases)}
              </p>
              {variant.number === representative ? (
                <p>The first variant of this group</p>
              ) : (
                <Difference groupingId={groupingId} from={representative} to={variant.number} />
              )}
            </li>
          ))}
        </ul>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={MEMBER_PAGE}
        onMore={page.loadMore}
        noun="variants"
      />
    </>
  );
}

function Group(props: Props & { cluster: VariantCluster }) {
  const { groupingId, recorded, cluster } = props;
  const { representative, variants, cases } = cluster;
  const [open, setOpen] = useState(false);
  const id = useId();
  const action = `${open ? "Hide" : "Show"} the ${count(variants)} variants`;
  return (
    <li className={styles.group}>
      <div className={ui.sectionHead}>
        <h3>
          Group of <Link href={variantHref(groupingId, representative.number)}>variant {count(representative.number)}</Link>
        </h3>
      </div>
      <VariantLine groupingId={groupingId} variant={representative} recorded={recorded} />
      {variants === 1 ? (
        <p>
          No other variant is in this group · {caseLink(groupingId, representative.number, cases)}
        </p>
      ) : (
        <>
          <p>
            {counted(variants, "variant")}, {counted(cases, "case")}
          </p>
          <div className={ui.actions}>
            <button
              type="button"
              className={ui.button}
              aria-expanded={open}
              aria-controls={id}
              aria-label={`${action} in the group of variant ${representative.number}`}
              onClick={() => setOpen((value) => !value)}
            >
              {action}
            </button>
          </div>
          <div id={id} className={`${ui.section} ${styles.opened}`} hidden={!open}>
            {open ? <Members {...props} representative={representative.number} /> : null}
          </div>
        </>
      )}
    </li>
  );
}

/** The groups at one threshold, a page at a time. Give it a key that changes with the threshold. */
export function ClusterGroups(props: Props) {
  const { clusteringId, threshold } = props;
  const page = usePaged<VariantCluster>(
    `/api/v1/variant-clusterings/${clusteringId}/clusters?max_edits=${threshold}`,
    GROUP_PAGE,
  );
  if (page.error && page.items.length === 0) {
    return <ListFailure what="The groups" error={page.error} loading={page.loading} onRetry={page.loadMore} />;
  }
  return (
    <>
      {page.items.length > 0 ? (
        <ul className={styles.groups} role="list" aria-label="Groups" aria-busy={page.loading}>
          {page.items.map((cluster) => (
            <Group key={cluster.representative.number} {...props} cluster={cluster} />
          ))}
        </ul>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={GROUP_PAGE}
        onMore={page.loadMore}
        noun="groups"
      />
    </>
  );
}
