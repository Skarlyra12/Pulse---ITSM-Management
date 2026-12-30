import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet, getPresentation, type Presentation } from "@/lib/api";
import { callApi } from "@/lib/client";
import analyses from "@/test/organization/analyses-of-dataset.json";
import unorderedAnalyses from "@/test/organization/analyses-of-dataset-order-not-recorded.json";
import evaluations from "@/test/organization/evaluations-of-dataset.json";
import rules from "@/test/organization/sla-rules.json";
import groupings from "@/test/variants/grouping-list.json";

import DatasetPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn(), getPresentation: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok", data });

async function renderPage(
  variants: unknown,
  query: Record<string, string | string[]> = {},
  resourceNames: Presentation["resource_names"] = "recorded",
  organisation: Record<string, unknown> = {},
) {
  vi.mocked(getPresentation).mockResolvedValue({ resource_names: resourceNames });
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("/variants")) return variants;
    const lists: Record<string, unknown> = {
      "/organization?": organisation.analyses ?? ok({ items: [], next_cursor: null }),
      "/sla?": organisation.evaluations ?? ok({ items: [], next_cursor: null }),
      "/sla-rules?": organisation.rules ?? ok({ items: [], next_cursor: null }),
    };
    for (const [part, list] of Object.entries(lists)) if (path.includes(part)) return list;
    if (path.endsWith("/models")) return ok([]);
    return ok({
      id: "d",
      name: "Sample",
      version: 1,
      event_count: 23,
      case_count: 9,
      activity_count: 3,
      source: { filename: "e.csv", format: "csv", bytes: 1, sha256: "a".repeat(64) },
    });
  }) as typeof apiGet);
  vi.mocked(callApi).mockResolvedValue({ items: [], next_cursor: null });
  render(await DatasetPage({ params: Promise.resolve({ id: "d" }), searchParams: Promise.resolve(query) }));
}

const section = () => within(screen.getByRole("region", { name: "Variants" }));

describe("the section Variants of a dataset", () => {
  it("lists each grouping with its variants and cases, each linked", async () => {
    await renderPage(ok(groupings));
    const id = groupings.items[0]!.id;
    expect(section().getByRole("link", { name: "4 variants" }).getAttribute("href")).toBe(`/variants/${id}`);
    expect(section().getByRole("link", { name: "9" }).getAttribute("href")).toBe(`/variants/${id}/cases`);
    expect(section().getByRole("button", { name: "Find variants" })).toBeTruthy();
  });

  it("says that none is computed only when the list loaded empty", async () => {
    await renderPage(ok({ items: [], next_cursor: null }));
    expect(section().getByText("No variants computed yet")).toBeTruthy();
  });

  it("reports a list that did not load", async () => {
    await renderPage({ kind: "unreachable" });
    expect(section().getByText("Variants cannot be listed while the API is unavailable")).toBeTruthy();
    expect(section().queryByText("No variants computed yet")).toBeNull();
  });

  it("asks for the events of the case in the address, and of none when it is unreadable", async () => {
    await renderPage(ok(groupings), { case: "A 1" });
    expect((screen.getByRole("textbox", { name: "Case ID" }) as HTMLInputElement).value).toBe("A 1");
    expect(vi.mocked(callApi).mock.calls[0]![0]).toContain("case_id=A+1");
    cleanup();
    vi.mocked(callApi).mockClear();
    await renderPage(ok(groupings), { case: ["a", "b"] });
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct case");
    expect(callApi).not.toHaveBeenCalled();
  });
});

describe("the sections Resources and handovers and Service levels", () => {
  const region = (name: string) => within(screen.getByRole("region", { name }));
  const recorded = { analyses: ok(analyses), evaluations: ok(evaluations), rules: ok(rules) };

  it("lists each analysis and evaluation with its line, linked to its result", async () => {
    await renderPage(ok(groupings), {}, "recorded", recorded);
    const analysed = region("Resources and handovers");
    const line = analysed.getByRole("link", {
      name: "5 resources, 110 handovers in 100 cases with a completed activity",
    });
    expect(line.getAttribute("href")).toBe(`/organization/${analyses.items[0]!.id}`);
    expect(analysed.getByRole("button", { name: "Analyse resources" })).toBeTruthy();
    const levels = region("Service levels");
    const verdicts = levels.getByRole("link", {
      name: "3 met, 3 breached (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule applies to",
    });
    expect(verdicts.getAttribute("href")).toBe(`/sla/${evaluations.items[0]!.id}`);
    expect(levels.getByRole("button", { name: "Evaluate this rule" })).toBeTruthy();
    expect(levels.getByRole("link", { name: "SLA rules" }).getAttribute("href")).toBe("/sla-rules");
  });

  it("says at least when the order of some pairs is not recorded", async () => {
    await renderPage(ok(groupings), {}, "recorded", { analyses: ok(unorderedAnalyses) });
    expect(
      region("Resources and handovers").getByRole("link", {
        name:
          "4 resources, at least 10 handovers in 4 cases with a completed activity; " +
          "the order of 3 neighbouring pairs is not recorded",
      }),
    ).toBeTruthy();
  });

  it("says that nothing is stored only when the list loaded empty, and asks for a rule first", async () => {
    await renderPage(ok(groupings));
    expect(region("Resources and handovers").getByText("No analysis yet")).toBeTruthy();
    expect(region("Service levels").getByText("No evaluation yet")).toBeTruthy();
    expect(region("Service levels").getByRole("link", { name: "Import an SLA rule first" })).toBeTruthy();
  });

  it("reports lists that did not load", async () => {
    const down = { kind: "unreachable" };
    await renderPage(ok(groupings), {}, "recorded", { analyses: down, evaluations: down, rules: down });
    expect(screen.getByText("Analyses cannot be listed while the API is unavailable")).toBeTruthy();
    expect(screen.getByText("Evaluations cannot be listed while the API is unavailable")).toBeTruthy();
    expect(screen.getByText("SLA rules cannot be listed while the API is unavailable")).toBeTruthy();
    expect(screen.queryByText("No analysis yet")).toBeNull();
  });
});

describe("the section Events of a dataset", () => {
  const events = () => within(screen.getByRole("region", { name: "Events" }));

  it("says that resources are pseudonyms when the API says so", async () => {
    await renderPage(ok(groupings), {}, "pseudonymised");
    expect(await events().findByText(/Pseudonyms are not anonymity/)).toBeTruthy();
  });

  it("says nothing about pseudonyms when names are shown as recorded", async () => {
    await renderPage(ok(groupings));
    await act(async () => {});
    expect(getPresentation).toHaveBeenCalled();
    expect(events().queryByText(/pseudonym/i)).toBeNull();
  });
});
