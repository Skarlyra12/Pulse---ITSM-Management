/** The comparison of the recorded answers: two periods of one log, with a last step. */
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { VariantComparison } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import items from "@/test/variants/comparison-items.json";
import recorded from "@/test/variants/comparison.json";

import { ComparisonNotes, ComparisonTotals } from "./ComparisonFacts";
import { ComparisonSentences } from "./ComparisonSentences";
import { ComparisonTable } from "./ComparisonTable";

vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const comparison = recorded as VariantComparison;
const page = { ...items, next_cursor: null };
const ID = comparison.id;
const rowOf = (name: string) => screen.getByRole("rowheader", { name: new RegExp(`^${name}`) }).closest("tr")!;

describe("the sentences", () => {
  it("says what is new, gone and in both, and nothing new of the undetermined", () => {
    const { container } = render(<ComparisonSentences comparison={comparison} />);
    const said = [...container.querySelectorAll("p")].map((p) => p.textContent);
    // Classes of the recording: 1 common with 2 and 1 cases, 1 gone, 1 new, 2 undetermined.
    expect(said).toEqual([
      "1 variant, with 2 cases, is new.",
      "1 variant, with 1 case, disappeared.",
      "1 variant occurs in both.",
      "For 2 more, with 2 cases, the order of events at one instant is not recorded, so they cannot be called new or disappeared.",
    ]);
    // Two cases are new, and two are undetermined: each count opens the rows of its class.
    expect(screen.getAllByRole("link", { name: "2 cases" }).map((l) => l.getAttribute("href"))).toEqual([
      `/variant-comparisons/${ID}?change=only_in_b#variants`,
      `/variant-comparisons/${ID}?change=undetermined#variants`,
    ]);
    // New, gone and in both each open their rows.
    expect(screen.getAllByRole("link", { name: "1 variant" }).map((l) => l.getAttribute("href")!.split("?")[1])).toEqual([
      "change=only_in_b#variants",
      "change=only_in_a#variants",
      "change=common&unsure=false#variants",
    ]);
  });
});

describe("both sides", () => {
  it("opens every number onto its cases", () => {
    render(<ComparisonTotals comparison={comparison} />);
    const links = screen.getAllByRole("link").map((l) => [l.textContent, l.getAttribute("href")!.split("?")[1]]);
    expect(links).toEqual([
      ["3", "side=a"],
      ["5", "side=b"],
      ["1", "side=borderline_a"],
      ["0", "side=borderline_b"],
      ["0", "side=without_steps_a"],
      ["0", "side=without_steps_b"],
      ["0", "side=a&order_dependent=true"],
      ["1", "side=b&order_dependent=true"],
      ["0", "side=both"],
      ["3", "side=neither"],
    ]);
    // Both and neither belong to no side: they are a line below the table, not rows of it.
    expect(within(screen.getByRole("table")).queryByText(/both|neither/)).toBeNull();
    expect(screen.getByText(/on neither/).textContent).toBe("0 cases are selected on both sides, 3 on neither");
  });

  it("shows only the notes that apply", () => {
    render(<ComparisonNotes comparison={comparison} />);
    const notes = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(notes).toHaveLength(2);
    // A has 1 borderline and no order-dependent case, B the reverse.
    expect(notes[0]).toBe(
      "The order of simultaneous events is not recorded. In any row, the number of cases of A can be wrong by at most 1: 1 borderline case. In any row, the number of cases of B can be wrong by at most 1: 1 order-dependent case. Borderline cases could also raise the number of selected cases, which is what the shares are of",
    );
    expect(screen.getByRole("link", { name: "1 borderline case" }).getAttribute("href")).toBe(
      `/variant-comparisons/${ID}/cases?side=borderline_a`,
    );
    expect(screen.getByRole("link", { name: "1 order-dependent case" }).getAttribute("href")).toBe(
      `/variant-comparisons/${ID}/cases?side=b&order_dependent=true`,
    );
    expect(notes[1]).toContain("undetermined");
    // Both filters name a last step, so no note about unfinished cases; the limit was not reached.
    expect(document.body.textContent).not.toMatch(/unfinished|had not finished|limit/);
  });
});

describe("the table", () => {
  it("states each row's class, cases, shares and difference, with a link for every count", async () => {
    vi.mocked(callApi).mockResolvedValue(page);
    render(<ComparisonTable comparison={comparison} choice={{}} />);
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: "A, of 3" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "B, of 5" })).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "B minus A" })).toBeTruthy();

    const cells = (name: string) => within(rowOf(name)).getAllByRole("cell").map((cell) => cell.textContent);
    // 2 of 3 and 1 of 5: 20 - 66.67 = -46.7 points.
    // At narrow widths the denominator follows the share; the header says it when wide.
    expect(cells("Variant 3")).toEqual(["in both", "A2 cases66.7% of 3", "B1 case20% of 5", "B minus A−46.7 pp−1 case"]);
    expect(cells("Variant 6")).toEqual(["new", "A0 cases0% of 3", "B2 cases40% of 5", "B minus A+40 pp+2 cases"]);
    expect(cells("Variant 4")).toEqual(["disappeared", "A1 case33.3% of 3", "B0 cases0% of 5", "B minus A−33.3 pp−1 case"]);
    const links = within(rowOf("Variant 3")).getAllByRole("link", { name: /^[0-9]+$/ });
    expect(links.map((l) => l.getAttribute("href"))).toEqual([
      `/variant-comparisons/${ID}/cases?side=a&variant=3`,
      `/variant-comparisons/${ID}/cases?side=b&variant=3`,
    ]);
    expect(document.body.textContent).not.toContain("ran as");
  });

  it("words an undetermined row with the variant it could be, never as new", async () => {
    vi.mocked(callApi).mockResolvedValue(page);
    render(<ComparisonTable comparison={comparison} choice={{}} />);
    await screen.findByRole("table");
    const row = within(rowOf("Variant 1"));
    const classCell = row.getAllByRole("cell")[0]!;
    expect(classCell.textContent).toMatch(/^undeterminedCould be Variant 3, recorded as/);
    // The could-be line is in the class cell: the row header names only the row's own variant.
    expect(row.getByRole("rowheader").textContent).not.toContain("Could be");
    // One order-dependent case of B: the line reads as recorded, and the case opens.
    expect(row.getByText("Recorded as")).toBeTruthy();
    expect(row.getByRole("link", { name: "1 order-dependent" }).getAttribute("href")).toBe(
      `/variant-comparisons/${ID}/cases?side=b&variant=1&order_dependent=true`,
    );
    expect(row.getByText(/Could be/).textContent).toBe("Could be Variant 3, recorded as");
    const trace = row.getByRole("list", { name: "Steps of variant 3, which variant 1 could be" });
    expect(within(trace).getAllByRole("listitem").map((li) => li.textContent)).toEqual([
      "Register",
      "Categorise",
      "Close",
    ]);
    expect(rowOf("Variant 1").textContent).not.toMatch(/new|disappeared/);
  });

  it("draws both bars of every row on the comparison's largest share, hidden from readers", async () => {
    vi.mocked(callApi).mockResolvedValue(page);
    render(<ComparisonTable comparison={comparison} choice={{}} />);
    await screen.findByRole("table");
    const widths = (name: string) =>
      [...rowOf(name).querySelectorAll("svg[data-side]")].map(
        (svg) => svg.querySelector("svg")?.getAttribute("width") ?? null,
      );
    // The largest share is 2 of 3. Row 3: 2/3 fills, 1/5 is 0.2/0.6667 = 30%.
    expect(widths("Variant 3")[0]).toBe("100%");
    expect(parseFloat(widths("Variant 3")[1]!)).toBeCloseTo(30, 10);
    // 2/5 of 2/3 is 60%; no case, no bar.
    expect(widths("Variant 6")[0]).toBeNull();
    expect(parseFloat(widths("Variant 6")[1]!)).toBeCloseTo(60, 10);
    expect(rowOf("Variant 6").querySelector("svg")!.parentElement!.getAttribute("aria-hidden")).toBe("true");
  });

  it("narrows by class, each with its number, and announces the list once", async () => {
    vi.mocked(callApi).mockResolvedValue({ ...page, items: [items.items[1]] });
    render(<ComparisonTable comparison={comparison} choice={{ change: "only_in_b" }} />);
    const nav = within(screen.getByRole("navigation", { name: "Narrow by class" }));
    expect(nav.getAllByRole("link").map((l) => l.textContent)).toEqual([
      "All classes 5",
      "New 1",
      "Disappeared 1",
      "In both 1",
      "Undetermined 2",
    ]);
    expect(nav.getByRole("link", { name: "New 1" }).getAttribute("aria-current")).toBe("page");
    await waitFor(() => expect(screen.getByRole("status").textContent).toBe("New: 1 variant"));
    expect(vi.mocked(callApi).mock.calls[0]![0]).toBe(
      `/api/v1/variant-comparisons/${ID}/variants?change=only_in_b&limit=50`,
    );
  });

  it("reports rows that did not load as a failure, never as an empty list", async () => {
    vi.mocked(callApi).mockRejectedValue(new ApiProblem(503, "Query timeout", undefined, "about:blank", "r"));
    render(<ComparisonTable comparison={comparison} choice={{}} />);
    expect(await screen.findByRole("button", { name: "Try again" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("The variants could not be loaded: Query timeout");
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByText("No variants")).toBeNull();
  });
});
