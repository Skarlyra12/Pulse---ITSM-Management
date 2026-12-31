/**
 * The five pages of the analysis, over the recorded answers. The recorded answers hold names; the
 * second rendering of a page switches only the answer of the presentation operation to
 * `pseudonymised`, so no test here asserts a code.
 */
import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import AnalysisCasePage from "@/app/organization/[id]/case/page";
import AnalysisCasesPage from "@/app/organization/[id]/cases/page";
import HandoversPage from "@/app/organization/[id]/handovers/page";
import AnalysisPage from "@/app/organization/[id]/page";
import ResourcePage from "@/app/organization/[id]/resources/[number]/page";
import { apiGet, getPresentation } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import {
  HANDOVER_SENTENCE,
  LEAST_NUMBERS,
  PAIRS_ORDER,
  RESOURCES_ORDER,
  RETURN_SENTENCE,
  WORKLOAD_SENTENCE,
} from "@/lib/organization";
import analysisOrdered from "@/test/organization/analysis.json";
import analysisUnordered from "@/test/organization/analysis-order-not-recorded.json";
import ordered from "@/test/organization/cases.json";
import unorderedCases from "@/test/organization/cases-order-not-recorded.json";
import unattributed from "@/test/organization/cases-unattributed-step.json";
import oneCase from "@/test/organization/case.json";
import handoversBetween from "@/test/organization/handovers-between.json";
import handoversOfCase from "@/test/organization/handovers-of-case.json";
import handoversUnordered from "@/test/organization/handovers-of-case-order-not-recorded.json";
import pairs from "@/test/organization/pairs.json";
import pairsUnordered from "@/test/organization/pairs-order-not-recorded.json";
import resources from "@/test/organization/resources.json";
import resourcesUnordered from "@/test/organization/resources-order-not-recorded.json";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("not found");
  },
}));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn(), getPresentation: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const NOTICE = /Pseudonyms are not anonymity/;
const ok = (data: unknown) => ({ kind: "ok" as const, data });

type World = {
  analysis: typeof analysisOrdered;
  resources: typeof resources;
  pairs: typeof pairs;
  cases: typeof ordered;
  handovers: typeof handoversBetween;
};
const ITSM: World = { analysis: analysisOrdered, resources, pairs, cases: ordered, handovers: handoversBetween };
const UNORDERED = {
  analysis: analysisUnordered,
  resources: resourcesUnordered,
  pairs: pairsUnordered,
  cases: unorderedCases,
  handovers: handoversUnordered,
} as unknown as World;

/** Answers the reads of the server pages and of the client lists from one recorded analysis. */
// A narrowed request is answered with unchanged rows of a recorded list, selected here: no narrowed
// answer is recorded.
function answer(world: World, resourceNames: "recorded" | "pseudonymised" = "recorded") {
  vi.mocked(getPresentation).mockResolvedValue({ resource_names: resourceNames });
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    const url = new URL(path, "http://pulse");
    if (url.pathname.startsWith("/api/v1/datasets/")) return ok({ name: "Incidents", version: 1 });
    if (url.pathname.endsWith("/resources")) {
      const number = Number(url.searchParams.get("number"));
      return ok({ items: world.resources.items.filter((r) => r.resource.number === number), next_cursor: null });
    }
    if (url.pathname.endsWith("/cases")) {
      const id = url.searchParams.get("case_id");
      return ok({ items: world.cases.items.filter((c) => c.case_id === id), next_cursor: null });
    }
    return ok(world.analysis);
  }) as typeof apiGet);
  vi.mocked(callApi).mockImplementation((async (path: string) => {
    const url = new URL(path, "http://pulse");
    if (url.pathname.endsWith("/resources")) return world.resources;
    if (url.pathname.endsWith("/pairs")) {
      const of = Number(url.searchParams.get("resource"));
      if (!of) return world.pairs;
      return { items: world.pairs.items.filter((p) => p.a.number === of || p.b.number === of), next_cursor: null };
    }
    if (url.pathname.endsWith("/handovers")) return world.handovers;
    return world.cases;
  }) as typeof callApi);
}

const q = (query: Record<string, string> = {}) => Promise.resolve(query);
const p = (more: object = {}) => Promise.resolve({ id: ITSM.analysis.id, ...more } as never);

async function show(page: Promise<React.ReactNode>) {
  render(await page);
  await act(async () => {});
}

const PAGES: [string, () => Promise<React.ReactNode>][] = [
  ["the analysis", () => AnalysisPage({ params: p(), searchParams: q() })],
  ["one resource", () => ResourcePage({ params: p({ number: "4" }) })],
  ["the handovers", () => HandoversPage({ params: p(), searchParams: q({ from: "1", to: "2" }) })],
  ["the cases of a resource", () => AnalysisCasesPage({ params: p(), searchParams: q({ resource: "1" }) })],
  ["one case", () => AnalysisCasePage({ params: p(), searchParams: q({ case: "INC-000001" }) })],
];

/** Everything a reader meets: the text and the accessible names. */
function heard(): string {
  const named = [...document.querySelectorAll("[aria-label], [title], [alt]")].flatMap((element) =>
    ["aria-label", "title", "alt"].map((name) => element.getAttribute(name) ?? ""),
  );
  return [document.body.textContent, ...named].join(" ");
}

const BANNED =
  /\b(productivity|utilisation|utilization|performance|efficiency|best|worst|top|rework|inefficient|inefficiency|bounce|ping-pong|rank)\b/i;

describe.each(["recorded", "pseudonymised"] as const)("the words of the pages (%s)", (mode) => {
  it.each(PAGES)("%s uses no word about merit or rework but in the two sentences", async (_, page) => {
    answer(ITSM, mode);
    await show(page());
    const text = heard().replaceAll(WORKLOAD_SENTENCE, "").replaceAll(RETURN_SENTENCE, "");
    expect(text.match(BANNED)?.[0]).toBeUndefined();
    expect(Boolean(screen.queryAllByText(NOTICE).length)).toBe(mode === "pseudonymised");
  });
});

describe("the sentences that each page keeps", () => {
  it("the analysis has the two sentences and the two orders", async () => {
    answer(ITSM);
    await show(PAGES[0]![1]());
    expect(screen.getAllByText(WORKLOAD_SENTENCE).length).toBeGreaterThan(0);
    expect(screen.getByText(RETURN_SENTENCE)).toBeTruthy();
    expect(screen.getByText(RESOURCES_ORDER)).toBeTruthy();
    expect(screen.getByText(PAIRS_ORDER)).toBeTruthy();
    expect(screen.getByText(HANDOVER_SENTENCE)).toBeTruthy();
    expect(screen.queryByText(LEAST_NUMBERS)).toBeNull();
  });

  it("one resource has both sentences and the order of its pairs", async () => {
    answer(ITSM);
    await show(PAGES[1]![1]());
    expect(screen.getByText(WORKLOAD_SENTENCE)).toBeTruthy();
    expect(screen.getByText(RETURN_SENTENCE)).toBeTruthy();
    expect(screen.getByText(PAIRS_ORDER)).toBeTruthy();
  });

  it("says when the mode of the deployment cannot be read", async () => {
    answer(ITSM);
    vi.mocked(getPresentation).mockRejectedValue(new Error("down"));
    await show(PAGES[0]![1]());
    expect(screen.getByRole("alert").textContent).toBe(
      "Whether this deployment replaces resource names by pseudonyms cannot be read",
    );
  });
});

describe("the sentence on handovers, above every list of them", () => {
  const theCase = { ...ITSM, cases: oneCase, handovers: handoversOfCase } as unknown as World;
  const ofACase = () => screen.getByRole("list", { name: "Handovers of this case" });
  const table = () => screen.getByRole("table");

  it.each([
    ["one case", theCase, () => AnalysisCasePage({ params: p(), searchParams: q({ case: "INC-000001" }) }), ofACase],
    ["the handovers of a pair", ITSM, () => HandoversPage({ params: p(), searchParams: q({ from: "1", to: "2" }) }), table],
    ["the handovers of a case", theCase, () => HandoversPage({ params: p(), searchParams: q({ case: "INC-000001" }) }), table],
  ])("stands before the list on %s", async (_, world, page, list) => {
    answer(world);
    await show(page());
    const sentence = screen.getByText(HANDOVER_SENTENCE);
    expect(sentence.compareDocumentPosition(list()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

describe("the notice of pseudonyms, when a list fails", () => {
  const fail = () => Promise.reject(new ApiProblem(503, "Query timeout", undefined, "about:blank", "r"));

  it.each([
    ["the analysis", PAGES[0]![1], "The resources"],
    ["one resource", PAGES[1]![1], "The pairs"],
    ["the handovers", PAGES[2]![1], "The handovers"],
  ])("stands on %s with every list read failed", async (_, page, what) => {
    answer(ITSM, "pseudonymised");
    vi.mocked(callApi).mockImplementation(fail as typeof callApi);
    await show(page());
    expect(screen.getAllByText(NOTICE).length).toBeGreaterThan(0);
    const said = screen.getAllByRole("alert").map((a) => a.textContent);
    expect(said.some((text) => text?.includes(`${what} could not be loaded: Query timeout`))).toBe(true);
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("stands on the analysis while only the resources fail and the pairs show their labels", async () => {
    answer(ITSM, "pseudonymised");
    const answered = vi.mocked(callApi).getMockImplementation()!;
    vi.mocked(callApi).mockImplementation(((path: string) =>
      new URL(path, "http://pulse").pathname.endsWith("/resources") ? fail() : answered(path)) as typeof callApi);
    await show(PAGES[0]![1]());
    expect(screen.getByText(NOTICE)).toBeTruthy();
    expect(screen.getByRole("table").textContent).toContain(pairs.items[0]!.a.label);
  });
});

describe("the figures of the analysis", () => {
  it("opens each resource figure, and the shares add up to the attributed steps", async () => {
    answer(ITSM);
    await show(PAGES[0]![1]());
    const table = screen.getAllByRole("table")[0]!;
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(resources.items.length);
    const first = within(rows[0]!).getAllByRole("link");
    const id = ITSM.analysis.id;
    expect(first.map((a) => a.getAttribute("href"))).toEqual([
      `/organization/${id}/resources/1`,
      `/organization/${id}/cases?resource=1`,
      `/organization/${id}/cases?resource=1`,
      `/organization/${id}/handovers?from=1`,
      `/organization/${id}/handovers?to=1`,
      `/organization/${id}/cases?returned_to=1`,
      `/organization/${id}/cases?may_return_to=1`,
    ]);
    expect(rows[0]!.textContent).toContain("240 of 396 (60.6%)");
    expect(resources.items.reduce((sum, r) => sum + r.steps, 0)).toBe(analysisOrdered.attributed_steps);
    expect(pairs.items.reduce((sum, x) => sum + x.handovers_ab + x.handovers_ba, 0)).toBe(
      analysisOrdered.neighbouring.handovers.pairs,
    );
  });

  it("keeps each sentence with links one element inside its paragraph", async () => {
    answer(ITSM);
    await show(PAGES[0]![1]());
    for (const name of ["What was counted", "Neighbouring steps", "Returns"]) {
      const region = screen.getByRole("region", { name });
      const paragraph = within(region).getAllByRole("link")[0]!.closest("p")!;
      expect(paragraph.childNodes).toHaveLength(1);
      expect(paragraph.firstElementChild?.tagName).toBe("SPAN");
    }
  });

  it("shows the matrix, with the accessible text of an empty cell", async () => {
    answer(ITSM);
    await show(PAGES[0]![1]());
    const matrix = screen.getByRole("table", { name: "Handovers from the resource of the row to that of the column" });
    expect(within(matrix).getAllByRole("row")).toHaveLength(resources.items.length + 1);
    expect(within(matrix).getAllByText("no handover").length).toBeGreaterThan(0);
  });

  it("says above the cases of a resource what the list does not show", async () => {
    answer(ITSM);
    await show(PAGES[3]![1]());
    expect(screen.getByText("Cases with a step by Service Desk L1")).toBeTruthy();
    expect(
      screen.getByText(
        "Service Desk L1 has 240 steps in these 100 cases. This list does not show how many of a case's steps " +
          "are Service Desk L1's; the events of a case show them.",
      ),
    ).toBeTruthy();
    expect(screen.getByText(RETURN_SENTENCE)).toBeTruthy();
  });

  it("adds a column for a figure that is a sum over the rows", async () => {
    answer({ ...ITSM, cases: unattributed as typeof ordered });
    await show(AnalysisCasesPage({ params: p(), searchParams: q({ unattributed_step: "true" }) }));
    expect(screen.getByText("Cases with a step that names no resource")).toBeTruthy();
    expect(screen.getByText("The 175 steps are the sum of the last column over these 100 cases.")).toBeTruthy();
    expect(screen.getByRole("columnheader", { name: "Steps with no resource" })).toBeTruthy();
  });

  it("writes a handover of a case with its records, and links its events", async () => {
    answer({ ...ITSM, cases: oneCase, handovers: handoversOfCase } as unknown as World);
    await show(PAGES[4]![1]());
    expect(screen.getByText("record 3, Service Desk L1, to record 4, Network Ops")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Events of this case" }).getAttribute("href")).toContain("case=INC-000001");
    expect(screen.getByRole("link", { name: "5 completed activities, 2 of them name a resource; 2 resources" })).toBeTruthy();
    expect(screen.getByText("Does not return")).toBeTruthy();
    expect(screen.queryByText(RETURN_SENTENCE)).toBeNull();
  });
});

describe("the uncertainty of the order", () => {
  it.each([
    ["the analysis", () => AnalysisPage({ params: p(), searchParams: q() })],
    ["one resource", () => ResourcePage({ params: p({ number: "1" }) })],
    ["the handovers", () => HandoversPage({ params: p(), searchParams: q({ case: "C4" }) })],
    ["the cases", () => AnalysisCasesPage({ params: p(), searchParams: q() })],
    ["one case", () => AnalysisCasePage({ params: p(), searchParams: q({ case: "C4" }) })],
  ])("%s keeps the least numbers", async (_, page) => {
    answer(UNORDERED);
    await show(page());
    expect(screen.getAllByText(LEAST_NUMBERS).length).toBeGreaterThan(0);
  });

  it("gives the two bounds, and a case that returns and may return says both", async () => {
    answer(UNORDERED);
    await show(AnalysisPage({ params: p(), searchParams: q() }));
    expect(document.body.textContent).toContain("The log holds at least 10 and at most 13 handovers.");
    cleanup();
    await show(AnalysisCasePage({ params: p(), searchParams: q({ case: "C4" }) }));
    expect(screen.getByRole("link", { name: "Team Cedar" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Team Amber" })).toBeTruthy();
    expect(screen.getByText(RETURN_SENTENCE)).toBeTruthy();
  });
});

describe("the states", () => {
  it("says that the matrix and the lists are loading, and shows none as empty", async () => {
    answer(ITSM);
    vi.mocked(callApi).mockReturnValue(new Promise<never>(() => {}));
    await show(PAGES[0]![1]());
    expect(screen.getByText("Loading the matrix")).toBeTruthy();
    // The resources and the pairs.
    expect(screen.getAllByText("Loading")).toHaveLength(2);
    expect(screen.queryByText("No resources")).toBeNull();
  });

  it("says an unreadable address and loads nothing", async () => {
    answer(ITSM);
    await show(AnalysisCasesPage({ params: p(), searchParams: q({ resource: "Service Desk L1" }) }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct resource");
    expect(callApi).not.toHaveBeenCalled();
    cleanup();
    await show(HandoversPage({ params: p(), searchParams: q() }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct from and to or case");
    cleanup();
    await show(AnalysisCasePage({ params: p(), searchParams: q() }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct case");
    cleanup();
    await show(AnalysisPage({ params: p(), searchParams: q({ handovers: "maybe" }) }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct handovers");
    cleanup();
    await show(ResourcePage({ params: p({ number: "0" }) }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct resource");
  });

  it("says that a resource or a case is not in the result, without repeating it", async () => {
    answer(ITSM);
    await show(ResourcePage({ params: p({ number: "99" }) }));
    expect(screen.getByText("This result has no such resource")).toBeTruthy();
    cleanup();
    await show(AnalysisCasePage({ params: p(), searchParams: q({ case: "nothing" }) }));
    expect(screen.getByText("This result has no such case")).toBeTruthy();
    expect(document.body.textContent).not.toContain("nothing");
  });

  it("says on the handovers page that the case is not in the result, and loads no list", async () => {
    answer(ITSM);
    await show(HandoversPage({ params: p(), searchParams: q({ case: "nothing" }) }));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Handovers");
    expect(screen.getByText("This result has no such case")).toBeTruthy();
    expect(document.body.textContent).not.toContain("nothing");
    expect(callApi).not.toHaveBeenCalled();
  });

  it("is not found when the result is gone, and says when the API is away", async () => {
    vi.mocked(apiGet).mockResolvedValue({ kind: "not_found" });
    await expect(AnalysisPage({ params: p(), searchParams: q() })).rejects.toThrow("not found");
    vi.mocked(apiGet).mockResolvedValue({ kind: "unreachable" });
    await show(AnalysisPage({ params: p(), searchParams: q() }));
    expect(screen.getByText("The analysis cannot be shown while the API is unavailable")).toBeTruthy();
  });

  it("reports a list that did not load and never shows it empty", async () => {
    answer(ITSM);
    vi.mocked(callApi).mockRejectedValue(new ApiProblem(503, "Query timeout", undefined, "about:blank", "r"));
    await show(PAGES[0]![1]());
    const said = screen.getAllByRole("alert").map((a) => a.textContent);
    for (const what of ["The resources", "The pairs", "The matrix"]) {
      expect(said.some((text) => text?.includes(`${what} could not be loaded: Query timeout`))).toBe(true);
    }
    expect(screen.queryByText("No resources")).toBeNull();
  });

});
