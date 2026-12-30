"use client";

import Link from "next/link";

import type { SlaRuleSummary } from "@/lib/api";
import { count, instant } from "@/lib/format";
import { limitWords, ruleHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import { PagedRows } from "./PagedRows";
import styles from "./organization.module.css";

export function RuleList() {
  return (
    <PagedRows<SlaRuleSummary>
      path="/api/v1/sla-rules"
      size={50}
      noun="SLA rules"
      what="The SLA rules"
      label="SLA rule rows"
      rowKey={(rule) => rule.id}
      head={
        <>
          <th scope="col">Name</th>
          <th scope="col" className={ui.numeric}>
            Conditions
          </th>
          <th scope="col">Limit</th>
          <th scope="col">Imported</th>
        </>
      }
      row={(rule) => (
        <>
          <th scope="row" className={styles.name}>
            <Link href={ruleHref(rule.id)}>{rule.name}</Link>
          </th>
          <td className={ui.numeric}>{count(rule.conditions)}</td>
          <td>{limitWords(rule.within_seconds)}</td>
          <td className={`${ui.mono} ${ui.nowrap}`}>{instant(rule.created_at)}</td>
        </>
      )}
    />
  );
}
