import type { VariantRef } from "@/lib/api";

import { TraceLine } from "./TraceLine";
import styles from "./variants.module.css";

const SHOWN_STEPS = 12;

/** The first steps of a variant, "recorded as" where the order of the file is not proven. */
export function VariantLine({
  groupingId,
  variant,
  recorded,
}: {
  groupingId: string;
  variant: VariantRef;
  recorded: boolean;
}) {
  const shown = variant.first_steps.slice(0, SHOWN_STEPS);
  return (
    <div className={styles.variantCell}>
      {recorded ? <span className={styles.recorded}>Recorded as</span> : null}
      <TraceLine
        label={`Steps of variant ${variant.number}`}
        steps={shown}
        hidden={variant.step_count - shown.length}
        moreHref={`/variants/${groupingId}/variants/${variant.number}`}
      />
    </div>
  );
}
