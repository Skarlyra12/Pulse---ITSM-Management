/** A form and an alignment as lines of text: the trace line of Phase 05, with the instant. */
import Link from "next/link";

import type { AlignmentMove } from "@/lib/api";
import { byName } from "@/lib/conformance";
import { count } from "@/lib/format";
import { ordinal } from "@/lib/variants";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** `steps` cut by `instants`; an instant that `steps` does not hold whole is the last group. */
export function byInstant<T>(steps: T[], instants: number[]): T[][] {
  const groups: T[][] = [];
  let from = 0;
  for (const size of instants) {
    if (from >= steps.length) break;
    groups.push(steps.slice(from, from + size));
    from += size;
  }
  return groups;
}

/**
 * A shortened line, from the names that a list carries: it ends before an instant that does
 * not fit whole in `limit` steps, never inside it. A first instant that alone is longer than
 * `limit` is shown whole, since a line must show something. An instant that the names do not
 * carry whole is never shown.
 */
export function firstInstants(steps: string[], instants: number[], limit: number): string[][] {
  const shown: string[][] = [];
  let count = 0;
  for (const size of instants) {
    if (count + size > steps.length || (count > 0 && count + size > limit)) break;
    shown.push(steps.slice(count, count + size));
    count += size;
  }
  return shown;
}

/** Which time each step of an activity is, counted along the line. */
function counter() {
  const occurred = new Map<string, number>();
  return (activity: string) => {
    const times = (occurred.get(activity) ?? 0) + 1;
    occurred.set(activity, times);
    return times;
  };
}

function Step({ activity, times, word }: { activity: string; times: number | null; word?: string }) {
  return (
    <span>
      {word ? `${word}: ` : null}
      {activity}
      {times !== null && times > 1 ? (
        <>
          {" "}
          <span className={styles.times}>
            <span aria-hidden="true">({times})</span>
            <span className={ui.visuallyHidden}>{ordinal(times)} time</span>
          </span>
        </>
      ) : null}
    </span>
  );
}

/**
 * One item for each instant; its steps are joined by "+", and it says so. `among` are the
 * missing steps that an alignment places between two of them: written after the steps, so
 * that no step of the instant is said to come before another.
 */
function Instant({ steps, among = [] }: { steps: React.ReactNode[]; among?: React.ReactNode[] }) {
  const several = steps.length > 1;
  return (
    <li className={several ? styles.instant : undefined}>
      {[...steps, ...among].map((step, index) => (
        <span key={index}>
          {index > 0 ? " + " : null}
          {step}
        </span>
      ))}
      {several ? <span className={ui.visuallyHidden}> at the same instant</span> : null}
    </li>
  );
}

export function FormLine({
  label,
  groups,
  hidden = 0,
  moreHref,
}: {
  label: string;
  /** The activity names, instant by instant. */
  groups: string[][];
  /** Steps after the shown ones. */
  hidden?: number;
  moreHref?: string;
}) {
  const times = counter();
  return (
    // Safari drops the list role of a list without markers: it is said again.
    <ol className={styles.trace} role="list" aria-label={label}>
      {groups.map((group, index) => (
        <Instant
          key={index}
          steps={group.map((activity, place) => (
            <Step key={place} activity={activity} times={times(activity)} />
          ))}
        />
      ))}
      {hidden > 0 && moreHref ? (
        <li key="more">
          <Link href={moreHref}>and {count(hidden)} more</Link>
        </li>
      ) : null}
    </ol>
  );
}

/**
 * The moves of an alignment, one item for each instant: an instant is never split. A missing
 * step has no instant and no time of its own.
 */
export function AlignmentLine({ label, moves }: { label: string; moves: AlignmentMove[] }) {
  const items: { steps: AlignmentMove[]; missing: AlignmentMove[] }[] = [];
  // Missing moves that wait for the next step, to see whether they stand inside an instant.
  let waiting: AlignmentMove[] = [];
  const own = (move: AlignmentMove) => ({ steps: [], missing: [move] });
  for (const move of moves) {
    if (move.instant === null) {
      waiting.push(move);
      continue;
    }
    const last = items.at(-1);
    if (last && last.steps[0]?.instant === move.instant) {
      last.steps.push(move);
      last.missing.push(...waiting);
    } else {
      items.push(...waiting.map(own), { steps: [move], missing: [] });
    }
    waiting = [];
  }
  items.push(...waiting.map(own));

  const times = counter();
  const step = (move: AlignmentMove) => (
    <Step
      key={move.place}
      activity={move.activity}
      times={move.kind === "missing" ? null : times(move.activity)}
      word={move.kind === "synchronous" ? undefined : move.kind}
    />
  );
  return (
    <ol className={styles.trace} role="list" aria-label={label}>
      {items.map((item) => (
        <Instant
          key={(item.steps[0] ?? item.missing[0])!.place}
          steps={[...item.steps].sort(byName).map(step)}
          among={item.missing.map(step)}
        />
      ))}
    </ol>
  );
}
