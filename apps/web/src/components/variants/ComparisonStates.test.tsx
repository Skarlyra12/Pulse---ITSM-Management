/**
 * The recorded states of a comparison, and the sentence for each combination of totals.
 * Only the sentences are a function of totals that the tests build; rows are recorded.
 */
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { VariantComparison } from "@/lib/api";
import { callApi } from "@/lib/client";
import type { ClassChoice } from "@/lib/variants";
import limitItems from "@/test/variants/comparison-limit-reached-items.json";
import limit from "@/test/variants/comparison-limit-reached.json";
import notChangeItems from "@/test/variants/comparison-not-a-change-items.json";
import notChange from "@/test/variants/comparison-not-a-change.json";
import emptyItems from "@/test/variants/comparison-one-side-empty-items.json";
import empty from "@/test/variants/comparison-one-side-empty.json";
import unsureItems from "@/test/variants/comparison-unsure-items.json";
import unsure from "@/test/variants/comparison-unsure.json";
import items from "@/test/variants/comparison-items.json";
import recorded from "@/test/variants/comparison.json";

import { ComparisonNotes } from "./ComparisonFacts";
import { ComparisonSentences } from "./ComparisonSentences";
import { ComparisonTable } from "./ComparisonTable";
import { ShareBars } from "./ShareBars";

vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const as = (value: object) => value as VariantComparison;
const said = (comparison: VariantComparison) => {
  const { container } = render(<ComparisonSentences comparison={comparison} />);
  return [...container.querySelectorAll("p")].map((p) => p.textContent);
};
const notes = (comparison: VariantComparison) => {
  render(<ComparisonNotes comparison={comparison} />);
  return screen.queryAllByRole("listitem").map((li) => li.textContent!);
};
async function table(comparison: VariantComparison, rows: { items: object[] }, choice: ClassChoice = {}) {
  vi.mocked(callApi).mockResolvedValue({ ...rows, next_cursor: null });
  const view = render(<ComparisonTable comparison={comparison} choice={choice} />);
  await screen.findByRole("table");
  return view;
}
const rowOf = (name: string) => screen.getByRole("rowheader", { name: new RegExp(`^${name}`) }).closest("tr")!;
const classOf = (name: string) => within(rowOf(name)).getAllByRole("cell")[0]!.textContent;

const NOT_A_CHANGE =
  "Nothing here is called new or disappeared. That needs two periods, A ending no later than B begins, with the same first and last steps.";

describe("unsure common variants", () => {
  it("are a number of their own, and nothing can be ruled out while they are there", () => {
    expect(said(as(unsure))).toEqual([
      "No variant can be called new.",
      "No variant can be said to have disappeared.",
      "1 variant occurs in both.",
      "1 more was recorded in both, with 1 case in A and 1 case in B, but another order of simultaneous events could put it on one side only.",
    ]);
    for (const name of ["1 case"]) {
      expect(screen.getAllByRole("link", { name }).map((l) => l.getAttribute("href"))).toEqual([
        `/variant-comparisons/${unsure.id}?unsure=true#variants`,
        `/variant-comparisons/${unsure.id}?unsure=true#variants`,
      ]);
    }
  });

  it("say so in their row", async () => {
    await table(as(unsure), unsureItems);
    expect(classOf("Variant 1")).toBe("in both");
    expect(classOf("Variant 2")).toBe("in both, if the order is right");
  });

  it("come with the note about cases that may be unfinished, with no last step chosen", () => {
    expect(notes(as(unsure)).some((text) => text.includes("had not finished"))).toBe(true);
  });
});

describe("a comparison with one side empty", () => {
  it("never says new or disappeared, and gives the reason", async () => {
    expect(said(as(empty))).toEqual([
      "No variant is only in B.",
      "5 variants, with 6 cases, are only in A.",
      "No variant is recorded in both.",
      "B selects no case, so nothing here is called new or disappeared.",
    ]);
    cleanup();
    await table(as(empty), emptyItems);
    render(<ComparisonNotes comparison={as(empty)} />);
    expect(classOf("Variant 6")).toBe("only in A");
    expect(screen.getByRole("link", { name: "Only in A 5" })).toBeTruthy();
    // Nothing but the table and the notes is on the page here: neither word is used.
    expect(document.body.textContent).not.toMatch(/\bnew\b|disappeared/i);
    // No shares, so no difference and no bars.
    expect(screen.queryByRole("columnheader", { name: "B minus A" })).toBeNull();
    expect(document.querySelector("svg")).toBeNull();
  });
});

describe("a comparison that reached its limit", () => {
  it("counts the unchecked variants apart, each number linked to their rows", () => {
    expect(said(as(limit))).toEqual([
      "1 variant, with 2 cases, is new.",
      "1 variant, with 1 case, disappeared.",
      "1 variant occurs in both.",
      "For 1 more, with 1 case, the order of events at one instant is not recorded, so it cannot be called new or disappeared.",
      "4 more, with 4 cases, were not checked, so they cannot be called new or disappeared.",
    ]);
    expect(screen.getByRole("link", { name: "4 cases" }).getAttribute("href")).toBe(
      `/variant-comparisons/${limit.id}?change=not_checked#variants`,
    );
  });

  it("states the limit, and words the unchecked rows as not checked", async () => {
    expect(notes(as(limit))).toContain("The limit of 3 compared steps was reached after 3. 4 variants were not checked");
    cleanup();
    await table(as(limit), limitItems);
    for (const number of [2, 5, 7, 8]) expect(classOf(`Variant ${number}`)).toBe("not checked");
  });
});

describe("a comparison that does not read as a change", () => {
  it("says only in A and only in B", () => {
    expect(said(as(notChange))).toEqual([
      "No variant can be called only in B.",
      "1 variant, with 1 case, is only in A.",
      "2 variants occur in both.",
      "For 1 more, with 1 case, the order of events at one instant is not recorded, so it cannot be called only in A or only in B.",
      NOT_A_CHANGE,
    ]);
  });

  it("has no note about unfinished cases", () => {
    expect(notes(as(notChange)).join()).not.toContain("had not finished");
  });

  it("says when a variant could be itself, without repeating its steps", async () => {
    await table(as(notChange), notChangeItems);
    expect(classOf("Variant 2")).toBe("only in A");
    expect(classOf("Variant 5")).toBe(
      "undeterminedCould be this variant itself: the other side has it only in borderline cases",
    );
    expect(within(rowOf("Variant 5")).getAllByRole("list")).toHaveLength(1);
  });
});

describe("the sentences for each combination of totals", () => {
  type Counts = Partial<Record<"a" | "b" | "both" | "open" | "unchecked" | "unsure", number>> & {
    selected?: [number, number];
    reads?: boolean;
    /** Borderline and order-dependent cases of a side: none unless given. */
    ofA?: Uncertain;
    ofB?: Uncertain;
  };
  type Uncertain = Partial<Record<"borderline" | "order_dependent", number>>;
  /** Totals with these numbers of variants; each variant has one case on each of its sides. */
  function totals(counts: Counts) {
    const { a = 0, b = 0, both = 0, open = 0, unchecked = 0, unsure: u = 0, selected = [9, 9], reads = true } = counts;
    const exact = { borderline: 0, order_dependent: 0 };
    // Variants that are not decided sit on the side that selects cases.
    const undecided: [number, number] = selected[1] === 0 ? [1, 0] : [0, 1];
    const row = (change: string, variants: number, sides: [number, number]) => ({
      change,
      variants,
      a_cases: variants * sides[0],
      b_cases: variants * sides[1],
    });
    return as({
      ...recorded,
      reads_as_change: reads,
      totals_a: { ...recorded.totals_a, ...exact, ...counts.ofA, selected: selected[0] },
      totals_b: { ...recorded.totals_b, ...exact, ...counts.ofB, selected: selected[1] },
      classes: [
        row("common", both + u, [1, 1]),
        row("only_in_a", a, [1, 0]),
        row("only_in_b", b, [0, 1]),
        row("undetermined", open, undecided),
        row("not_checked", unchecked, undecided),
      ],
      common_unsure: { variants: u, a_cases: u, b_cases: u },
    });
  }
  const nothingNew = ["No variant is new.", "No variant disappeared."];
  const cannot = "the order of events at one instant is not recorded, so";

  it.each<[string, Counts, string[]]>([
    // Neither side has a borderline or an order-dependent case, so the sentences stay flat.
    ["nothing at all differs", { both: 1 }, [...nothingNew, "1 variant occurs in both."]],
    [
      "a borderline case in B",
      { both: 1, ofB: { borderline: 1 } },
      ["No variant can be called new.", "No variant disappeared.", "1 variant occurs in both."],
    ],
    [
      "an order-dependent case in B",
      { both: 1, ofB: { order_dependent: 1 } },
      ["No variant can be called new.", "No variant disappeared.", "1 variant occurs in both."],
    ],
    [
      "a borderline case in A",
      { both: 1, ofA: { borderline: 1 } },
      ["No variant is new.", "No variant can be said to have disappeared.", "1 variant occurs in both."],
    ],
    [
      "an order-dependent case in A",
      { both: 1, ofA: { order_dependent: 1 } },
      ["No variant is new.", "No variant can be said to have disappeared.", "1 variant occurs in both."],
    ],
    [
      "not a change, with a borderline case in B",
      { both: 1, reads: false, ofB: { borderline: 1 } },
      ["No variant can be called only in B.", "No variant is only in A.", "1 variant occurs in both.", NOT_A_CHANGE],
    ],
    [
      "not a change, with an order-dependent case in A",
      { both: 1, reads: false, ofA: { order_dependent: 1 } },
      ["No variant is only in B.", "No variant can be called only in A.", "1 variant occurs in both.", NOT_A_CHANGE],
    ],
    [
      "several of each",
      { a: 3, b: 2, both: 4 },
      ["2 variants, with 2 cases, are new.", "3 variants, with 3 cases, disappeared.", "4 variants occur in both."],
    ],
    ["nothing in both", {}, [...nothingNew, "No variant is recorded in both."]],
    [
      "something open and nothing before it",
      { open: 2 },
      [
        "No variant can be called new.",
        "No variant can be said to have disappeared.",
        "No variant is recorded in both.",
        `For 2 variants, with 2 cases, ${cannot} they cannot be called new or disappeared.`,
      ],
    ],
    [
      "only unsure common variants",
      { unsure: 2 },
      [
        "No variant can be called new.",
        "No variant can be said to have disappeared.",
        "2 variants were recorded in both, with 2 cases in A and 2 cases in B, but another order of simultaneous events could put them on one side only.",
      ],
    ],
    [
      "both sides empty",
      { selected: [0, 0] },
      ["Neither A nor B selects a case, so there is nothing to compare."],
    ],
    [
      "A empty",
      { b: 1, selected: [0, 1] },
      [
        "1 variant, with 1 case, is only in B.",
        "No variant is only in A.",
        "No variant is recorded in both.",
        "A selects no case, so nothing here is called new or disappeared.",
      ],
    ],
    [
      // B can hold borderline cases, which keep a variant of A undetermined.
      "B empty with undetermined variants",
      { open: 2, selected: [9, 0] },
      [
        "No variant can be called only in B.",
        "No variant can be called only in A.",
        "No variant is recorded in both.",
        `For 2 variants, with 2 cases, ${cannot} they cannot be called only in A or only in B.`,
        "B selects no case, so nothing here is called new or disappeared.",
      ],
    ],
    [
      "B empty with only unchecked variants open",
      { a: 1, unchecked: 2, selected: [9, 0] },
      [
        "No variant can be called only in B.",
        "1 variant, with 1 case, is only in A.",
        "No variant is recorded in both.",
        "2 more, with 2 cases, were not checked, so they cannot be called only in A or only in B.",
        "B selects no case, so nothing here is called new or disappeared.",
      ],
    ],
    [
      "not a change",
      { a: 2, b: 1, reads: false },
      [
        "1 variant, with 1 case, is only in B.",
        "2 variants, with 2 cases, are only in A.",
        "No variant is recorded in both.",
        NOT_A_CHANGE,
      ],
    ],
  ])("%s", (_name, counts, sentences) => {
    expect(said(totals(counts))).toEqual(sentences);
  });
});

describe("the largest error from order", () => {
  const side = (borderline: number, order_dependent: number) => ({
    ...recorded.totals_a,
    borderline,
    order_dependent,
  });
  const note = (a: ReturnType<typeof side>, b: ReturnType<typeof side>) =>
    notes(as({ ...recorded, totals_a: a, totals_b: b })).find((text) => text.startsWith("The order of"));
  const LEAD = "The order of simultaneous events is not recorded.";

  it("adds the two parts of a side, each linked, and says when a side is not affected", () => {
    expect(note(side(2, 1), side(0, 0))).toBe(
      `${LEAD} In any row, the number of cases of A can be wrong by at most 3: 1 order-dependent case and 2 borderline cases. The numbers of cases of B are not affected: it has no order-dependent or borderline case. Borderline cases could also raise the number of selected cases, which is what the shares are of`,
    );
    expect(screen.getByRole("link", { name: "1 order-dependent case" }).getAttribute("href")).toBe(
      `/variant-comparisons/${recorded.id}/cases?side=a&order_dependent=true`,
    );
    expect(screen.getByRole("link", { name: "2 borderline cases" }).getAttribute("href")).toBe(
      `/variant-comparisons/${recorded.id}/cases?side=borderline_a`,
    );
  });

  it("says nothing of borderline cases where there is none", () => {
    expect(note(side(0, 0), side(0, 2))).toBe(
      `${LEAD} The numbers of cases of A are not affected: it has no order-dependent or borderline case. In any row, the number of cases of B can be wrong by at most 2: 2 order-dependent cases`,
    );
  });

  it("is not shown when neither side has either", () => {
    expect(note(side(0, 0), side(0, 0))).toBeUndefined();
  });
});

describe("the rows and the address", () => {
  it("replaces the rows when the class changes", async () => {
    const view = await table(as(recorded), items);
    vi.mocked(callApi).mockResolvedValue({ items: [items.items[1]], next_cursor: null });
    view.rerender(<ComparisonTable comparison={as(recorded)} choice={{ change: "only_in_b" }} />);
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("New: 1 variant"));
    expect(screen.getAllByRole("row")).toHaveLength(2);
    expect(screen.queryByRole("rowheader", { name: /^Variant 3/ })).toBeNull();
  });

  it("announces a list that no link names, and marks no link", async () => {
    await table(as(unsure), unsureItems, { change: "common" });
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe("In both, certain or not: 2 variants"),
    );
    expect(document.querySelector("[aria-current]")).toBeNull();
  });
});

describe("a share under 0.1 percent", () => {
  it("reads so in the table", async () => {
    // No recording has 1,000 cases: only A's denominator is raised, the rows are recorded.
    await table(as({ ...recorded, totals_a: { ...recorded.totals_a, selected: 3000 } }), items);
    // Variant 4 has 1 case of A: 1 of 3,000 is 0.033%.
    expect(within(rowOf("Variant 4")).getAllByRole("cell")[1]!.textContent).toBe("A1 case<0.1% of 3,000");
  });
});

describe("the smallest bar", () => {
  it("is 1 px beside its share of the scale", () => {
    const { container } = render(
      <ShareBars a={1} b={0} selectedA={3000} selectedB={3} largest={{ cases: 2, selected: 3 }} />,
    );
    const widths = [...container.querySelectorAll('svg[data-side="a"] > svg')].map((s) => s.getAttribute("width"));
    // 1 of 3,000 against 2 of 3 is 0.05% of the width: under a pixel, so 1 px lies over it.
    expect(parseFloat(widths[0]!)).toBeCloseTo(0.05, 10);
    expect(widths[1]).toBe("1");
    expect(container.querySelector('svg[data-side="b"] > svg')).toBeNull();
  });
});
