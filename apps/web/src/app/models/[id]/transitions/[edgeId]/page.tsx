import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActivityName } from "@/components/ActivityName";
import { CaseCounts } from "@/components/CaseCounts";
import { apiGet, type Transition } from "@/lib/api";
import { count } from "@/lib/format";

import ui from "../../../../ui.module.css";
import { TransitionPairs } from "./TransitionPairs";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Transition evidence" };

export default async function TransitionPage({
  params,
}: {
  params: Promise<{ id: string; edgeId: string }>;
}) {
  const { id, edgeId } = await params;
  const base = `/api/v1/models/${encodeURIComponent(id)}/transitions/${encodeURIComponent(edgeId)}`;
  const result = await apiGet<Transition>(base);
  if (result.kind === "not_found") notFound();
  if (result.kind === "unreachable") {
    return <p className={ui.summary}>The transition cannot be shown while the API is unavailable</p>;
  }
  const transition = result.data;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="transition-title">
        <div className={ui.sectionHead}>
          <h1 id="transition-title" className={ui.pageTitle}>
            <ActivityName activity={transition.source.activity} lifecycle={transition.source.lifecycle} />
            {" → "}
            <ActivityName activity={transition.target.activity} lifecycle={transition.target.lifecycle} />
          </h1>
          <Link href={`/models/${id}`}>Back to the model</Link>
        </div>
        <dl className={ui.facts}>
          <div>
            <dt>Times observed</dt>
            <dd>{count(transition.occurrences)}</dd>
          </div>
          <div>
            <dt>Cases</dt>
            <dd>{count(transition.cases)}</dd>
          </div>
        </dl>
      </section>
      <CaseCounts path={`${base}/cases`} unit="Times" />
      <TransitionPairs path={`${base}/pairs`} />
    </div>
  );
}
