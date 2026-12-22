import type { VariantComparison } from "@/lib/api";

import styles from "./variants.module.css";

/**
 * Two bars, A above B, that repeat numbers of their row, on one scale for the whole
 * comparison: the largest share of any row fills the width. Hidden from screen readers.
 */
export function ShareBars({
  a,
  b,
  selectedA,
  selectedB,
  largest,
}: {
  a: number;
  b: number;
  selectedA: number;
  selectedB: number;
  largest: NonNullable<VariantComparison["largest_share"]>;
}) {
  const width = (cases: number, selected: number) =>
    `${((cases * largest.selected) / (selected * largest.cases)) * 100}%`;
  return (
    <span className={styles.bars} aria-hidden="true">
      {(
        [
          ["a", a, selectedA, styles.barA],
          ["b", b, selectedB, styles.barB],
        ] as const
      ).map(([side, cases, selected, tone]) => (
        <svg key={side} data-side={side} height="6" width="100%">
          {cases > 0 ? (
            <>
              <rect className={tone} height="6" width={width(cases, selected)} />
              {/* A share above zero is at least 1 px wide. */}
              <rect className={tone} height="6" width="1" />
            </>
          ) : null}
        </svg>
      ))}
    </span>
  );
}
