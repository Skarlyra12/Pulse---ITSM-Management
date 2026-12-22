import Link from "next/link";

import type { VariantClustering } from "@/lib/api";
import { count, counted } from "@/lib/format";

import { leftOutSentence, REASONS, totalVariants } from "./clusters";
import styles from "./variants.module.css";

/** Which variants take part, and which do not and why. Shown without a click. */
export function ClusterScope({ clustering }: { clustering: VariantClustering }) {
  const { scope, grouping_id } = clustering;
  const total = totalVariants(clustering);
  const taking = scope.taking_part.variants;
  // The ranking is the list of all variants.
  const all = <Link href={`/variants/${grouping_id}`}>{count(total)}</Link>;
  return (
    <ul className={styles.lines} aria-label="Variants that take part">
      <li>
        {total === 0 ? (
          "No variant takes part"
        ) : taking === total ? (
          total === 1 ? (
            <>The {all} variant takes part</>
          ) : (
            <>
              All {all} variants take part
            </>
          )
        ) : (
          <>
            {taking === 0 ? "None" : count(taking)} of {taking === 0 ? "the " : null}
            {all} {total === 1 ? "variant" : "variants"} {taking <= 1 ? "takes" : "take"} part
            {taking > 0
              ? `: those with at least ${counted(clustering.min_cases, "case")} and at most ${counted(clustering.max_steps, "step")}`
              : null}
          </>
        )}
      </li>
      {REASONS.map((reason) => {
        const part = scope[reason];
        if (part.variants === 0) return null;
        return (
          <li key={reason}>
            <a href={`#left-out-${reason}`}>{counted(part.variants, "variant")}</a>{" "}
            {leftOutSentence(reason, part, clustering)}
          </li>
        );
      })}
    </ul>
  );
}
