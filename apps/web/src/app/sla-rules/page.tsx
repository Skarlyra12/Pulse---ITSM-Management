import type { Metadata } from "next";
import Link from "next/link";

import { ImportRule } from "@/components/organization/ImportRule";
import { RuleList } from "@/components/organization/RuleList";

import ui from "../ui.module.css";

export const metadata: Metadata = { title: "SLA rules" };

export default function SlaRulesPage() {
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="rules-title">
        <p>
          <Link href="/">Back to the datasets</Link>
        </p>
        <h1 id="rules-title" className={ui.pageTitle}>
          SLA rules
        </h1>
        <RuleList />
      </section>
      <section className={ui.section} aria-labelledby="import-title">
        <div className={ui.sectionHead}>
          <h2 id="import-title">Import</h2>
        </div>
        <ImportRule />
      </section>
    </div>
  );
}
