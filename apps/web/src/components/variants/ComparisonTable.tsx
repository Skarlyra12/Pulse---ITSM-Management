"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { PagedFooter } from "@/components/PagedFooter";
import { ScrollTable } from "@/components/ScrollTable";
import type { VariantComparison, VariantComparisonItem } from "@/lib/api";
import { count, counted } from "@/lib/format";
import { usePaged } from "@/lib/usePaged";
import {
  caseDifference,
  classParams,
  type ClassChoice,
  classWords,
  comparisonCasesHref,
  mayReadAsChange,
  shareDifference,
  variantShare,
  withQuery,
} from "@/lib/variants";

import ui from "../../app/ui.module.css";
import { classHref, classTotals } from "./ComparisonSentences";
import { ListFailure } from "./ListFailure";
import { ShareBars } from "./ShareBars";
import { TraceLine } from "./TraceLine";
import styles from "./variants.module.css";

const PAGE_SIZE = 50;
const SHOWN_STEPS = 12;

/** The narrowings of the table, each with its number of variants. */
function choices(comparison: VariantComparison) {
  const change = mayReadAsChange(comparison);
  const unsure = comparison.common_unsure.variants;
  const of = (kind: Parameters<typeof classTotals>[1]) => classTotals(comparison, kind).variants;
  const all = comparison.classes.reduce((sum, item) => sum + item.variants, 0);
  const list: { choice: ClassChoice; words: string; variants: number }[] = [
    { choice: {}, words: "all classes", variants: all },
    { choice: { change: "only_in_b" }, words: classWords("only_in_b", false, change), variants: of("only_in_b") },
    { choice: { change: "only_in_a" }, words: classWords("only_in_a", false, change), variants: of("only_in_a") },
    { choice: { change: "common", unsure: false }, words: "in both", variants: of("common") - unsure },
    { choice: { unsure: true }, words: classWords("common", true, change), variants: unsure },
    { choice: { change: "undetermined" }, words: "undetermined", variants: of("undetermined") },
    { choice: { change: "not_checked" }, words: "not checked", variants: of("not_checked") },
  ];
  return list;
}

const same = (a: ClassChoice, b: ClassChoice) => classParams(a).toString() === classParams(b).toString();

const sentence = (words: string) => `${words.charAt(0).toUpperCase()}${words.slice(1)}`;

/** What is announced for a list: its link, or what an address can ask for without one. */
function summaryOf(comparison: VariantComparison, choice: ClassChoice): string {
  const known = choices(comparison);
  const current = known.find((item) => same(item.choice, choice));
  if (current) return `${sentence(current.words)}: ${counted(current.variants, "variant")}`;
  if (choice.change === "common") {
    return `In both, certain or not: ${counted(classTotals(comparison, "common").variants, "variant")}`;
  }
  const rest = known[0]!.variants - comparison.common_unsure.variants;
  return `All but the unsure ones: ${counted(rest, "variant")}`;
}

/** The rows of a comparison, all or of one class. The address holds the class. */
export function ComparisonTable({
  comparison,
  choice,
}: {
  comparison: VariantComparison;
  choice: ClassChoice;
}) {
  // The live region stays while the rows are replaced, so that each new list is announced.
  const [status, setStatus] = useState("");
  const path = withQuery(`/api/v1/variant-comparisons/${comparison.id}/variants`, classParams(choice));
  const known = choices(comparison);
  const current = known.find((item) => same(item.choice, choice));
  return (
    <>
      <nav aria-label="Narrow by class">
        <ul className={styles.classes}>
          {known
            .filter((item) => item.variants > 0 || item === current)
            .map((item) => (
              <li key={item.words}>
                <Link
                  href={classHref(comparison.id, item.choice)}
                  scroll={false}
                  aria-current={item === current ? "page" : undefined}
                >
                  {sentence(item.words)} {count(item.variants)}
                </Link>
              </li>
            ))}
        </ul>
      </nav>
      <p role="status" className={ui.visuallyHidden}>
        {status}
      </p>
      <Rows
        key={path}
        path={path}
        comparison={comparison}
        summary={summaryOf(comparison, choice)}
        onStatus={setStatus}
      />
    </>
  );
}

function Rows({
  path,
  comparison,
  summary,
  onStatus,
}: {
  path: string;
  comparison: VariantComparison;
  /** What to announce once the rows are there. */
  summary: string;
  onStatus: (message: string) => void;
}) {
  const page = usePaged<VariantComparisonItem>(path, PAGE_SIZE);
  const failed = Boolean(page.error) && page.items.length === 0;
  const message = failed
    ? page.loading
      ? ""
      : `The variants could not be loaded: ${page.error}`
    : page.loading && page.items.length === 0
      ? ""
      : summary;
  useEffect(() => onStatus(message), [message, onStatus]);

  if (failed) {
    return (
      <ListFailure
        what="The variants"
        error={page.error!}
        loading={page.loading}
        onRetry={page.loadMore}
        announce={false}
      />
    );
  }
  const { totals_a: a, totals_b: b, largest_share: largest } = comparison;
  // With one side empty there are no shares, so no difference of shares and no bars.
  const shares = a.selected > 0 && b.selected > 0;
  return (
    <>
      {page.items.length > 0 ? (
        <ScrollTable label="Variants of the comparison">
          <table className={`${ui.table} ${styles.ranking} ${styles.comparison}`} role="table" aria-busy={page.loading}>
            <thead role="rowgroup">
              <tr role="row">
                <th scope="col" role="columnheader">
                  Variant
                </th>
                <th scope="col" role="columnheader">
                  Class
                </th>
                <th scope="col" role="columnheader" className={ui.numeric}>
                  A, of {count(a.selected)}
                </th>
                <th scope="col" role="columnheader" className={ui.numeric}>
                  B, of {count(b.selected)}
                </th>
                {shares ? (
                  <th scope="col" role="columnheader" className={ui.numeric}>
                    B minus A
                  </th>
                ) : null}
              </tr>
            </thead>
            <tbody role="rowgroup">
              {page.items.map((item) => (
                <Row key={item.variant.number} item={item} comparison={comparison} shares={shares} largest={largest} />
              ))}
            </tbody>
          </table>
        </ScrollTable>
      ) : null}
      <PagedFooter
        shown={page.items.length}
        next={page.next}
        loading={page.loading}
        error={page.error}
        pageSize={PAGE_SIZE}
        onMore={page.loadMore}
        noun="variants"
      />
    </>
  );
}

function Row({
  item,
  comparison,
  shares,
  largest,
}: {
  item: VariantComparisonItem;
  comparison: VariantComparison;
  shares: boolean;
  largest: VariantComparison["largest_share"];
}) {
  const { id, grouping_id: groupingId, totals_a: a, totals_b: b } = comparison;
  const { number, first_steps: names, step_count: steps } = item.variant;
  const href = `/variants/${groupingId}/variants/${number}`;
  const shown = names.slice(0, SHOWN_STEPS);
  const other = item.could_be;

  const side = (name: "a" | "b", cases: number, dependent: number, selected: number) => (
    <td role="cell" className={ui.numeric}>
      <span className={styles.label}>{name.toUpperCase()}</span>
      <Link href={comparisonCasesHref(id, name, { variant: number })}>{count(cases)}</Link>{" "}
      {cases === 1 ? "case" : "cases"}
      {/* Where the header row is hidden, the denominator follows what it divides. */}
      {shares ? (
        <span className={styles.under}>
          {variantShare(cases, selected)}
          <span className={styles.of}> of {count(selected)}</span>
        </span>
      ) : (
        <span className={styles.of}> of {count(selected)}</span>
      )}
      {dependent > 0 ? (
        <span className={`${styles.under} ${styles.dependent}`}>
          <Link href={comparisonCasesHref(id, name, { variant: number, order_dependent: "true" })}>
            {count(dependent)} order-dependent
          </Link>
        </span>
      ) : null}
    </td>
  );

  return (
    <tr role="row">
      <th scope="row" role="rowheader" className={styles.traceColumn}>
        <span className={styles.variantCell}>
          <Link href={href}>Variant {count(number)}</Link>
          {item.a_order_dependent + item.b_order_dependent > 0 ? (
            <span className={styles.recorded}>Recorded as</span>
          ) : null}
          <TraceLine
            label={`Steps of variant ${number}`}
            steps={shown}
            hidden={steps - shown.length}
            moreHref={href}
          />
        </span>
      </th>
      <td role="cell" className={other ? `${styles.classCell} ${styles.couldBe}` : styles.classCell}>
        {classWords(item.change, item.unsure, mayReadAsChange(comparison))}
        {other && other.number === number ? (
          <span className={styles.could}>
            Could be this variant itself: the other side has it only in borderline cases
          </span>
        ) : other ? (
          <span className={styles.could}>
            <span className={styles.recorded}>
              Could be{" "}
              <Link href={`/variants/${groupingId}/variants/${other.number}`}>
                Variant {count(other.number)}
              </Link>
              , recorded as
            </span>
            <TraceLine
              label={`Steps of variant ${other.number}, which variant ${number} could be`}
              steps={other.first_steps.slice(0, SHOWN_STEPS)}
              hidden={other.step_count - Math.min(other.first_steps.length, SHOWN_STEPS)}
              moreHref={`/variants/${groupingId}/variants/${other.number}`}
            />
          </span>
        ) : null}
      </td>
      {side("a", item.a_cases, item.a_order_dependent, a.selected)}
      {side("b", item.b_cases, item.b_order_dependent, b.selected)}
      {shares ? (
        <td role="cell" className={`${ui.numeric} ${styles.diffCell}`}>
          <span className={styles.label}>B minus A</span>
          {shareDifference(item.a_cases, a.selected, item.b_cases, b.selected)}
          <span className={styles.under}>{caseDifference(item.a_cases, item.b_cases)}</span>
          {largest ? (
            <ShareBars
              a={item.a_cases}
              b={item.b_cases}
              selectedA={a.selected}
              selectedB={b.selected}
              largest={largest}
            />
          ) : null}
        </td>
      ) : null}
    </tr>
  );
}
