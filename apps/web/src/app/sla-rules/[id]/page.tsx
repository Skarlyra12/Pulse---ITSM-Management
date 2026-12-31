import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { DeleteRule } from "@/components/organization/DeleteRule";
import { ResultHead } from "@/components/organization/ResultHead";
import styles from "@/components/organization/organization.module.css";
import { apiGet, type SlaRule } from "@/lib/api";
import { instant } from "@/lib/format";
import { ruleSentences, rulesHref, ruleUses } from "@/lib/organization";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "SLA rule" };

export default async function SlaRulePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await apiGet<SlaRule>(`/api/v1/sla-rules/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The rule cannot be shown while the API is unavailable</p>;
  }
  const rule = found.data;
  return (
    <div className={ui.stack}>
      <ResultHead back={rulesHref} backWords="Back to the SLA rules" title={rule.name} meta={`imported ${instant(rule.created_at)}`}>
        <div className={styles.answer}>
          {ruleSentences(rule).map((sentence) => (
            <p key={sentence}>{sentence}</p>
          ))}
        </div>
        <p className={`${ui.meta} ${styles.wrap}`}>checksum {rule.checksum}</p>
        <p className={ui.body}>{ruleUses(rule.results)}</p>
        <DeleteRule rule={rule} />
      </ResultHead>
    </div>
  );
}
