import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, callApi } from "@/lib/client";
import { NO_FILTER } from "@/lib/variants";
import filtered from "@/test/variants/ranking-filtered.json";
import ranking from "@/test/variants/ranking.json";

import { Ranking } from "./Ranking";

vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const last = (page: object) => ({ ...page, next_cursor: null });
const problem = new ApiProblem(503, "Query timeout", "The query was stopped", "urn:pulse:problem:provenance-timeout", "r");
const href = (name: string) => screen.getAllByRole("link", { name })[0]!.getAttribute("href");

describe("the ranking", () => {
  it("says it is loading, then shows rank, share of the selection and links to the cases", async () => {
    vi.mocked(callApi).mockResolvedValue(last(ranking));
    render(<Ranking groupingId="g" filter={NO_FILTER} onClear={() => {}} onStatus={() => {}} />);
    expect(screen.getByText("Loading the ranking")).toBeTruthy();
    const table = await screen.findByRole("table");
    expect(screen.getByText("3 of 4 variants cover 80% of these cases")).toBeTruthy();
    expect(within(table).getByRole("columnheader", { name: "Share of 7" })).toBeTruthy();
    const rows = within(table).getAllByRole("row").slice(1);
    // Three variants with 2 of 7 cases each: tied at rank 1, 28.6% each.
    expect(rows).toHaveLength(3);
    for (const row of rows) {
      expect(row.textContent).toContain("=1");
      expect(row.textContent).toContain("28.6%");
    }
    expect(within(rows[2]!).getByRole("link", { name: "Variant 3" }).getAttribute("href")).toBe("/variants/g/variants/3");
    expect(within(rows[2]!).getByRole("link", { name: "2" }).getAttribute("href")).toBe("/variants/g/cases?variant=3");
    // No row has an order-dependent case: no column, and nothing claims a recorded order.
    expect(screen.queryByRole("columnheader", { name: "Order-dependent cases" })).toBeNull();
    expect(screen.queryByText("Recorded as")).toBeNull();
    expect(screen.queryByText(/cases selected/)).toBeNull();
  });

  it("shows the selection's counts under a filter, each linked, with borderline cases", async () => {
    vi.mocked(callApi).mockResolvedValue(last(filtered));
    const filter = { ...NO_FILTER, from: "2026-03-02T00:00:00Z", ends_with: ["Close"] };
    const onClear = vi.fn();
    render(<Ranking groupingId="g" filter={filter} onClear={onClear} onStatus={() => {}} />);
    const row = within(await screen.findByRole("table")).getAllByRole("row")[1]!;
    // 3 selected + 1 borderline + 0 without steps + 7 out = 11 cases.
    expect(screen.getByText(/cases selected/).textContent).toBe("3 of 11 cases selected, 1 borderline");
    const query = "from=2026-03-02T00%3A00%3A00Z&ends_with=Close";
    expect(href("3")).toBe(`/variants/g/cases?${query}&outcome=selected`);
    expect(href("11")).toBe("/variants/g/cases");
    expect(href("1 borderline")).toBe(`/variants/g/cases?${query}&outcome=borderline`);
    // The row counts the selection (2 of 3), not the variant's 3 cases.
    expect(within(row).getByRole("link", { name: "2" }).getAttribute("href")).toBe(
      `/variants/g/cases?${query}&variant=3&outcome=selected`,
    );
    expect(row.textContent).toContain("66.7%");
    expect(vi.mocked(callApi).mock.calls[0]![0]).toContain(`/variant-groupings/g/variants?${query}&limit=50`);
    await userEvent.click(screen.getByRole("button", { name: "Clear the filter" }));
    expect(onClear).toHaveBeenCalled();
  });

  it("asks for the next page with the cursor, and keeps the rows", async () => {
    vi.mocked(callApi).mockResolvedValueOnce(ranking).mockResolvedValueOnce(last({ ...ranking, items: [] }));
    render(<Ranking groupingId="g" filter={NO_FILTER} onClear={() => {}} onStatus={() => {}} />);
    await userEvent.click(await screen.findByRole("button", { name: "Load 50 more" }));
    expect(await screen.findByText("3 shown · end of list")).toBeTruthy();
    expect(vi.mocked(callApi).mock.calls[1]![0]).toContain("cursor=%3Ccursor%3E");
  });

  it("reports a ranking that did not load as a failure, never as an empty one", async () => {
    vi.mocked(callApi).mockRejectedValueOnce(problem).mockResolvedValueOnce(last(ranking));
    const onStatus = vi.fn();
    render(<Ranking groupingId="g" filter={NO_FILTER} onClear={() => {}} onStatus={onStatus} />);
    const message = "The ranking could not be loaded: Query timeout: The query was stopped";
    expect(await screen.findByText(message)).toBeTruthy();
    // The text is in the document at the commit; the status is announced by an effect, which
    // React runs after it, in a task of its own. So the announcement is awaited, not assumed (TB-28).
    await waitFor(() => expect(onStatus).toHaveBeenLastCalledWith(message));
    expect(screen.queryByText(/No case/)).toBeNull();
    expect(screen.queryByText(/shown/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("table")).toBeTruthy();
  });
});
