"use client";

import Link from "next/link";

import { activityLabel, type GraphView, type Selection } from "@/lib/explorer";
import { count, counted } from "@/lib/format";

import styles from "./explorer.module.css";

type Props = {
  view: GraphView;
  modelId: string;
  selection: Selection;
  onSelect: (selection: Selection) => void;
};

function Fact({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{count(value)}</dd>
    </div>
  );
}

/** The selected element's actual counts, what the view hides around it, and its evidence. */
export function Inspector({ view, modelId, selection, onSelect }: Props) {
  const activities = new Map(view.activities.map((a) => [a.id, a]));
  const name = (id: string) => {
    const activity = activities.get(id);
    return activity ? activityLabel(activity) : "a hidden activity";
  };

  if (selection?.kind === "activity") {
    const activity = activities.get(selection.id);
    if (!activity) return <HiddenSelection onClear={() => onSelect(null)} />;
    const incoming = view.transitions.filter((t) => t.target === activity.id);
    const outgoing = view.transitions.filter((t) => t.source === activity.id);
    return (
      <aside className={styles.inspector} aria-label="Selected activity">
        <h2>{activityLabel(activity)}</h2>
        <dl className={styles.inspectorFacts}>
          <Fact label="Events" value={activity.occurrences} />
          <Fact label="Cases" value={activity.cases} />
          <Fact label="Starts a case" value={activity.starts} />
          <Fact label="Ends a case" value={activity.ends} />
        </dl>
        {activity.hidden_incoming + activity.hidden_outgoing > 0 ? (
          <p className={styles.count}>
            Hidden by the filter: {counted(activity.hidden_incoming, "incoming transition")} and{" "}
            {counted(activity.hidden_outgoing, "outgoing transition")}
          </p>
        ) : null}
        <Link href={`/models/${modelId}/activities/${activity.id}`}>
          The {counted(activity.occurrences, "event")} behind this count
        </Link>
        <TransitionList title="Comes from" items={incoming} describe={(t) => name(t.source)} onSelect={onSelect} />
        <TransitionList title="Leads to" items={outgoing} describe={(t) => name(t.target)} onSelect={onSelect} />
      </aside>
    );
  }

  if (selection?.kind === "transition") {
    const transition = view.transitions.find((t) => t.id === selection.id);
    if (!transition) return <HiddenSelection onClear={() => onSelect(null)} />;
    return (
      <aside className={styles.inspector} aria-label="Selected transition">
        <h2>
          {name(transition.source)} → {name(transition.target)}
        </h2>
        <dl className={styles.inspectorFacts}>
          <Fact label="Times observed" value={transition.occurrences} />
          <Fact label="Cases" value={transition.cases} />
        </dl>
        <p className={styles.count}>
          Each time, the second activity was recorded directly after the first in the same case.
          This is an observed succession, not a cause.
        </p>
        <Link href={`/models/${modelId}/transitions/${transition.id}`}>
          The {counted(transition.occurrences, "event pair")} behind this count
        </Link>
        <ul className={styles.links}>
          <li>
            <button type="button" onClick={() => onSelect({ kind: "activity", id: transition.source })}>
              Select {name(transition.source)}
            </button>
          </li>
          <li>
            <button type="button" onClick={() => onSelect({ kind: "activity", id: transition.target })}>
              Select {name(transition.target)}
            </button>
          </li>
        </ul>
      </aside>
    );
  }

  const starts = view.activities.filter((a) => a.starts > 0).sort((a, b) => b.starts - a.starts);
  const ends = view.activities.filter((a) => a.ends > 0).sort((a, b) => b.ends - a.ends);
  return (
    <aside className={styles.inspector} aria-label="Selection">
      <h2>Nothing selected</h2>
      <p>Select an activity or a transition to see its counts and the events behind them.</p>
      <BoundaryList title="Observed start activities" items={starts} value={(a) => a.starts} onSelect={onSelect} />
      <BoundaryList title="Observed end activities" items={ends} value={(a) => a.ends} onSelect={onSelect} />
      <p className={styles.count}>
        A case&apos;s first and last recorded events: where the log begins and ends it, not
        necessarily where the work did.
      </p>
    </aside>
  );
}

function TransitionList({
  title,
  items,
  describe,
  onSelect,
}: {
  title: string;
  items: GraphView["transitions"];
  describe: (t: GraphView["transitions"][number]) => string;
  onSelect: (selection: Selection) => void;
}) {
  if (items.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul className={styles.links}>
        {items.map((t) => (
          <li key={t.id}>
            <button type="button" onClick={() => onSelect({ kind: "transition", id: t.id })}>
              {describe(t)} <span className={styles.count}>{count(t.occurrences)}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function BoundaryList({
  title,
  items,
  value,
  onSelect,
}: {
  title: string;
  items: GraphView["activities"];
  value: (a: GraphView["activities"][number]) => number;
  onSelect: (selection: Selection) => void;
}) {
  if (items.length === 0) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul className={styles.links}>
        {items.map((a) => (
          <li key={a.id}>
            <button type="button" onClick={() => onSelect({ kind: "activity", id: a.id })}>
              {activityLabel(a)} <span className={styles.count}>{counted(value(a), "case")}</span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

function HiddenSelection({ onClear }: { onClear: () => void }) {
  return (
    <aside className={styles.inspector} aria-label="Selection">
      <h2>Hidden by the filter</h2>
      <p>The selected element is not part of this view. Lower the thresholds to show it again.</p>
      <ul className={styles.links}>
        <li>
          <button type="button" onClick={onClear}>
            Clear the selection
          </button>
        </li>
      </ul>
    </aside>
  );
}
