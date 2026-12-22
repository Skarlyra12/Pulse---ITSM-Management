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
  // Each bar is a viewport of its own, which cuts the outline at its edges: the outline
  // then adds nothing to the 6 px of height or to the width.
  const bar = (tone: string | undefined, size: string) => (
    <svg height="6" width={size}>
      <rect className={tone} height="100%" width="100%" />
    </svg>
  );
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
              {bar(tone, width(cases, selected))}
              {/* A share above zero is at least 1 px wide. */}
              {bar(tone, "1")}
            </>
          ) : null}
        </svg>
      ))}
    </span>
  );
}
