/** A form and an alignment as lines of text: the trace line of Phase 05, with the instant. */
import Link from "next/link";

import type { AlignmentMove } from "@/lib/api";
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

/** The whole instants that reach `limit` steps, from the names of a form that a list carries. */
export function firstInstants(steps: string[], instants: number[], limit: number): string[][] {
  const shown: string[][] = [];
  let count = 0;
  for (const [index, group] of byInstant(steps, instants).entries()) {
    // Never a part of an instant, unless the first one alone is longer than the names carried.
    if (count >= limit || (index > 0 && group.length < instants[index]!)) break;
    shown.push(group);
    count += group.length;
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

/** One item for each instant; its steps are joined by "+", and it says so. */
function Instant({ steps }: { steps: React.ReactNode[] }) {
  const several = steps.length > 1;
  return (
    <li className={several ? styles.instant : undefined}>
      {steps.map((step, index) => (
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
 * The moves of an alignment. The steps of one instant stand together while nothing is
 * between them; a missing step has no instant and no time of its own.
 */
export function AlignmentLine({ label, moves }: { label: string; moves: AlignmentMove[] }) {
  const times = counter();
  const groups: AlignmentMove[][] = [];
  for (const move of moves) {
    const last = groups.at(-1);
    if (move.instant !== null && last && last[0]!.instant === move.instant) last.push(move);
    else groups.push([move]);
  }
  return (
    <ol className={styles.trace} role="list" aria-label={label}>
      {groups.map((group) => (
        <Instant
          key={group[0]!.place}
          steps={group.map((move) => (
            <Step
              key={move.place}
              activity={move.activity}
              times={move.kind === "missing" ? null : times(move.activity)}
              word={move.kind === "synchronous" ? undefined : move.kind}
            />
          ))}
        />
      ))}
    </ol>
  );
}
