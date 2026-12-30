"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import type { OrganizationJob, SlaRulePage, SlaRuleSummary } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { DEMO, organizationJobHref, rulesHref, slaHref } from "@/lib/organization";

import ui from "../../ui.module.css";

/**
 * A choice of the imported rules and the button that evaluates this dataset. The first page of
 * rules comes with the page (`null`: it did not load); more are asked for on request.
 */
export function RequestSla({ datasetId, rules }: { datasetId: string; rules: SlaRulePage | null }) {
  const router = useRouter();
  const [items, setItems] = useState<SlaRuleSummary[]>(rules?.items ?? []);
  const [next, setNext] = useState(rules?.next_cursor ?? null);
  const [chosen, setChosen] = useState(rules?.items[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [moreError, setMoreError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  // The ref refuses a second press that arrives before the page is drawn again.
  const asking = useRef(false);
  const choice = useRef<HTMLSelectElement>(null);

  async function more() {
    if (asking.current) return;
    asking.current = true;
    setLoading(true);
    setMoreError(null);
    try {
      const params = new URLSearchParams({ limit: "100", cursor: next! });
      const page = await callApi<SlaRulePage>(`/api/v1/sla-rules?${params}`);
      setItems((previous) => [...previous, ...page.items]);
      setNext(page.next_cursor);
      // The button may leave with the last page: focus goes to the list it filled.
      choice.current?.focus();
    } catch (problem) {
      setMoreError(problem instanceof ApiProblem ? problem.message : "More rules could not be loaded.");
    }
    asking.current = false;
    setLoading(false);
  }

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const job = await callApi<OrganizationJob>(`/api/v1/datasets/${datasetId}/sla`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ rule_id: chosen }),
      });
      router.push(
        job.status === "completed" && job.outcome_id ? slaHref(job.outcome_id) : organizationJobHref(job.id),
      );
    } catch (problem) {
      if (!(problem instanceof ApiProblem)) setError("The request could not be sent.");
      else if (problem.type === "urn:pulse:problem:demo-read-only") setError(DEMO);
      else setError(problem.message);
      setBusy(false);
    }
  }

  const link = <Link href={rulesHref}>SLA rules</Link>;
  if (rules === null) {
    return (
      <div className={ui.form}>
        <p className={ui.summary}>SLA rules cannot be listed while the API is unavailable</p>
        <p>{link}</p>
      </div>
    );
  }
  if (items.length === 0) {
    return (
      <p>
        <Link href={rulesHref}>Import an SLA rule first</Link>
      </p>
    );
  }
  return (
    <div className={ui.form}>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="sla-rule">
          SLA rule
        </label>
        <select
          ref={choice}
          id="sla-rule"
          className={ui.select}
          value={chosen}
          onChange={(event) => setChosen(event.target.value)}
        >
          {items.map((rule) => (
            <option key={rule.id} value={rule.id}>
              {rule.name}
            </option>
          ))}
        </select>
      </div>
      <div className={ui.actions}>
        <button
          type="button"
          className={ui.buttonPrimary}
          disabled={busy}
          aria-describedby={error ? "sla-error" : undefined}
          onClick={submit}
        >
          Evaluate this rule
        </button>
        {next ? (
          <button type="button" className={ui.button} aria-disabled={loading} onClick={more}>
            Load more rules
          </button>
        ) : null}
        {link}
      </div>
      {moreError ? (
        <div className={ui.notice} role="alert">
          <p>{moreError}</p>
        </div>
      ) : null}
      {error ? (
        <div id="sla-error" className={ui.notice} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </div>
  );
}
