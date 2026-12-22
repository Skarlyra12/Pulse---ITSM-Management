"use client";

import { type FormEvent, useId, useState } from "react";

import { count } from "@/lib/format";
import {
  type CaseFilter,
  isBefore,
  MAX_NAMES,
  timeFromField,
  timeToField,
} from "@/lib/variants";

import ui from "../../app/ui.module.css";
import styles from "./variants.module.css";

type Errors = { from?: string; to?: string; starts_with?: string; ends_with?: string };

const TIME_HINT = "Write a UTC time as 2026-03-02 or 2026-03-02 09:00:00";

/** What the summary of a closed step list says. */
function summaryOf(chosen: string[]): string {
  if (chosen.length === 0) return "any activity";
  return chosen.length === 1 ? chosen[0]! : `${chosen[0]} and ${count(chosen.length - 1)} more`;
}

function Steps({
  legend,
  note,
  choices,
  chosen,
  onChange,
  failed,
  errors,
  error,
}: {
  legend: string;
  note?: string;
  choices: string[];
  chosen: string[];
  onChange: (next: string[]) => void;
  /** The activities could not be loaded: an empty list is then not evidence of none. */
  failed: boolean;
  /** The errors of the last check: a new object each time, so that each check opens again. */
  errors: Errors;
  error?: string;
}) {
  const id = useId();
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(Boolean(error));
  const [checked, setChecked] = useState(errors);
  if (checked !== errors) {
    setChecked(errors);
    if (error) setOpen(true);
  }
  const needle = search.trim().toLocaleLowerCase();
  const names = [...new Set([...chosen.filter((name) => !choices.includes(name)), ...choices])];
  const shown = names.filter((name) => name.toLocaleLowerCase().includes(needle));
  const summary = `${legend}: ${summaryOf(chosen)}`;
  return (
    <div className={styles.stepColumn}>
      {failed ? (
        <>
          <p className={styles.chosen}>{summary}</p>
          <div className={ui.notice} role="alert">
            <p>The activities could not be loaded; reload the page to choose a {legend.toLowerCase()}</p>
          </div>
        </>
      ) : (
        <details open={open} onToggle={(event) => setOpen(event.currentTarget.open)}>
          <summary className={styles.summary}>{summary}</summary>
          <fieldset
            className={`${ui.fieldset} ${styles.stepList}`}
            aria-describedby={error ? `${id}-error` : undefined}
          >
            <legend className={ui.visuallyHidden}>{legend}</legend>
            <label className={ui.hint} htmlFor={`${id}-search`}>
              Narrow the list of {legend.toLowerCase()} activities
            </label>
            <input
              id={`${id}-search`}
              type="search"
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${id}-error` : undefined}
              className={ui.input}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
            {shown.length === 0 ? <p className={ui.meta}>No activity matches</p> : null}
            <ul className={styles.checklist}>
              {shown.map((name) => (
                <li key={name}>
                  <label>
                    <input
                      type="checkbox"
                      checked={chosen.includes(name)}
                      onChange={(event) =>
                        onChange(
                          event.target.checked ? [...chosen, name] : chosen.filter((other) => other !== name),
                        )
                      }
                    />
                    <span>{name}</span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        </details>
      )}
      {error ? (
        <p id={`${id}-error`} className={styles.fieldError} role="alert">
          {error}
        </p>
      ) : null}
      {note ? <p className={ui.hint}>{note}</p> : null}
    </div>
  );
}

/** What the controls of one filter hold: the times as typed. */
export type FilterDraft = {
  from: string;
  to: string;
  starts_with: string[];
  ends_with: string[];
};

export function fields(filter: CaseFilter): FilterDraft {
  return {
    from: timeToField(filter.from),
    to: timeToField(filter.to),
    starts_with: filter.starts_with,
    ends_with: filter.ends_with,
  };
}

const UNREADABLE = "The address gives a value here that cannot be read";

/** The messages of the controls whose values in the address cannot be read. */
function addressErrors(unreadable: string[], filter: CaseFilter): Errors {
  const errors: Errors = {};
  if (unreadable.includes("From")) errors.from = UNREADABLE;
  // A readable To that is refused is one that does not come after From.
  if (unreadable.includes("To")) errors.to = filter.to ? "To has to be later than From" : UNREADABLE;
  if (unreadable.includes("First step")) errors.starts_with = UNREADABLE;
  if (unreadable.includes("Last step")) errors.ends_with = UNREADABLE;
  return errors;
}

/** From, To, first step and last step. It hands over a filter; the address holds it. */
export function FilterForm({
  filter,
  unreadable = [],
  activities,
  activitiesFailed,
  onApply,
}: {
  filter: CaseFilter;
  unreadable?: string[];
  /** Activities that have a step. */
  activities: string[];
  activitiesFailed: boolean;
  onApply: (next: CaseFilter) => void;
}) {
  const id = useId();
  const key = JSON.stringify([filter, unreadable]);
  const [draft, setDraft] = useState({ key, ...fields(filter) });
  const [errors, setErrors] = useState<Errors>(() => addressErrors(unreadable, filter));
  // The address changed (the filter was cleared, or the reader went back): show what it holds.
  if (draft.key !== key) {
    setDraft({ key, ...fields(filter) });
    setErrors(addressErrors(unreadable, filter));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    const found = readDraft(draft);
    setErrors(found.errors);
    if (found.filter) onApply(found.filter);
  }

  return (
    <form className={ui.form} onSubmit={submit} aria-label="Filter the cases" noValidate>
      <p id={`${id}-hint`} className={ui.hint}>
        {TIMES_HINT}
      </p>
      <FilterFields
        draft={draft}
        onChange={(next) => setDraft({ ...draft, ...next })}
        errors={errors}
        hintId={`${id}-hint`}
        activities={activities}
        activitiesFailed={activitiesFailed}
      />
      <div className={ui.actions}>
        <button type="submit" className={ui.buttonPrimary}>
          Apply the filter
        </button>
      </div>
    </form>
  );
}

export const TIMES_HINT =
  "Times are UTC, written as 2026-03-02 or 2026-03-02 09:00:00. From is included, To is not.";

/** The filter a draft describes, or the errors of its controls. */
export function readDraft(draft: FilterDraft): { filter: CaseFilter | null; errors: Errors } {
  const errors: Errors = {};
  const from = draft.from.trim() ? timeFromField(draft.from) : null;
  const to = draft.to.trim() ? timeFromField(draft.to) : null;
  if (draft.from.trim() && !from) errors.from = TIME_HINT;
  if (draft.to.trim() && !to) errors.to = TIME_HINT;
  else if (from && to && !isBefore(from, to)) errors.to = "To has to be later than From";
  for (const name of ["starts_with", "ends_with"] as const) {
    if (draft[name].length > MAX_NAMES) errors[name] = `Choose at most ${MAX_NAMES} activities`;
  }
  if (Object.keys(errors).length > 0) return { filter: null, errors };
  return { filter: { from, to, starts_with: draft.starts_with, ends_with: draft.ends_with }, errors };
}

/** The controls of one filter, shared by the ranking and by each side of a comparison. */
export function FilterFields({
  draft,
  onChange,
  errors,
  hintId,
  activities,
  activitiesFailed,
}: {
  draft: FilterDraft;
  onChange: (next: FilterDraft) => void;
  errors: Errors;
  /** The sentence that says how times are written. */
  hintId: string;
  activities: string[];
  activitiesFailed: boolean;
}) {
  const id = useId();
  return (
    // One grid for all four controls, so that their edges line up.
    <div className={styles.filterGrid}>
      {(["from", "to"] as const).map((name) => (
        <div key={name} className={ui.field}>
          <label className={ui.label} htmlFor={`${id}-${name}`}>
            {name === "from" ? "From" : "To"}
          </label>
          <input
            id={`${id}-${name}`}
            className={ui.input}
            value={draft[name]}
            placeholder="2026-03-02 09:00:00"
            aria-invalid={errors[name] ? true : undefined}
            aria-describedby={errors[name] ? `${hintId} ${id}-${name}-error` : hintId}
            onChange={(event) => onChange({ ...draft, [name]: event.target.value })}
          />
          {errors[name] ? (
            <p id={`${id}-${name}-error`} className={styles.fieldError} role="alert">
              {errors[name]}
            </p>
          ) : null}
        </div>
      ))}
      <Steps
        legend="First step"
        choices={activities}
        chosen={draft.starts_with}
        onChange={(starts_with) => onChange({ ...draft, starts_with })}
        failed={activitiesFailed}
        errors={errors}
        error={errors.starts_with}
      />
      <Steps
        legend="Last step"
        note="A chosen last step does not prove that a case is finished: work may have started after it"
        choices={activities}
        chosen={draft.ends_with}
        onChange={(ends_with) => onChange({ ...draft, ends_with })}
        failed={activitiesFailed}
        errors={errors}
        error={errors.ends_with}
      />
    </div>
  );
}
