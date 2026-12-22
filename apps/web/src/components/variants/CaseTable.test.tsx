import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, callApi } from "@/lib/client";
import filteredCases from "@/test/variants/cases-filtered.json";
import cases from "@/test/variants/cases.json";
import steps from "@/test/variants/variant-steps.json";

import { CaseTable } from "./CaseTable";
import { VariantSteps } from "./VariantSteps";

vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const problem = new ApiProblem(503, "Query timeout", undefined, "urn:pulse:problem:provenance-timeout", "r");

describe("the case list", () => {
  it("opens the events of each case", async () => {
    vi.mocked(callApi).mockResolvedValue({ ...cases, next_cursor: null });
    render(<CaseTable path="/cases" datasetId="d" groupingId="g" />);
    const link = await screen.findByRole("link", { name: "Events of case L1" });
    expect(link.getAttribute("href")).toBe("/datasets/d?case=L1#events");
    expect(screen.getByText("4 shown · end of list")).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "Under the filter" })).toBeNull();
  });

  it("shows the outcome under a filter and that a case is order-dependent", async () => {
    vi.mocked(callApi).mockResolvedValue(filteredCases);
    render(<CaseTable path="/cases" datasetId="d" groupingId="g" filtered />);
    const row = (await screen.findByRole("link", { name: "Events of case A5" })).closest("tr")!;
    expect(within(row).getByText("borderline")).toBeTruthy();
    expect(within(row).getByText("order-dependent")).toBeTruthy();
  });

  it("says that there are no cases only when the list loaded empty", async () => {
    vi.mocked(callApi).mockResolvedValue({ items: [], next_cursor: null });
    render(<CaseTable path="/cases" datasetId="d" groupingId="g" />);
    expect(await screen.findByText("No cases")).toBeTruthy();
  });

  it("reports a failed list as a failure", async () => {
    vi.mocked(callApi).mockRejectedValue(problem);
    render(<CaseTable path="/cases" datasetId="d" groupingId="g" />);
    expect((await screen.findByRole("alert")).textContent).toContain("The cases could not be loaded");
    expect(screen.queryByText("No cases")).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("the steps of one variant", () => {
  it("are paged above 200", async () => {
    vi.mocked(callApi).mockResolvedValue(steps);
    render(<VariantSteps groupingId="g" number={3} steps={201} />);
    expect(await screen.findByRole("button", { name: "Load 200 more" })).toBeTruthy();
    expect(screen.getByRole("list", { name: "Steps of variant 3" }).textContent).toBe("Check");
  });

  it("report a failed load, not an empty sequence", async () => {
    vi.mocked(callApi).mockRejectedValue(problem);
    render(<VariantSteps groupingId="g" number={3} steps={2} />);
    expect((await screen.findByRole("alert")).textContent).toContain("The steps could not be loaded");
    expect(screen.queryByRole("list")).toBeNull();
  });
});
