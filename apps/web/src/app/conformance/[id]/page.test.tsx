import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { callApi } from "@/lib/client";
import { STEPS_AT_ONE_INSTANT, WHAT_A_VERDICT_SAYS } from "@/lib/conformance";
import forms from "@/test/conformance/forms-first-page.json";
import reasonLimit from "@/test/conformance/forms-reason-limit.json";
import secondForms from "@/test/conformance/forms-second-page.json";
import smallBudgets from "@/test/conformance/result-small-budgets.json";
import decided from "@/test/conformance/result-all-decided.json";
import limited from "@/test/conformance/result-limited.json";
import nobodyAligned from "@/test/conformance/result-nobody-aligned.json";
import notCurrent from "@/test/conformance/result-not-current.json";
import bothScopes from "@/test/conformance/result-not-listed-both.json";
import formOnly from "@/test/conformance/result-not-listed-form.json";
import populations from "@/test/conformance/result-populations.json";
import undecided from "@/test/conformance/result-undecided.json";
import result from "@/test/conformance/result.json";

import ResultPage from "./page";

const notFound = vi.fn(() => {
  throw new Error("not found");
});
vi.mock("next/navigation", () => ({ notFound: () => notFound() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

beforeEach(() => {
  vi.mocked(callApi).mockResolvedValue(forms);
});

afterEach(() => {
  cleanup();
  vi.mocked(apiGet).mockReset();
  vi.mocked(callApi).mockReset();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });

async function renderPage(
  found: unknown,
  dataset: unknown = ok({ name: "Noisy ITSM", version: 1 }),
  query: Record<string, string> = {},
) {
  vi.mocked(apiGet).mockImplementation((async (path: string) =>
    path.includes("/datasets/") ? dataset : found) as typeof apiGet);
  render(await ResultPage({ params: Promise.resolve({ id: "r" }), searchParams: Promise.resolve(query) }));
}

const region = (name: string) => screen.getByRole("region", { name });
const plain = (element: Element) => element.textContent!.replace(/\s+/g, " ").trim();
const hrefs = (element: HTMLElement) =>
  within(element)
    .queryAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);

const base = `/conformance/${result.id}`;

describe("the result page", () => {
  it("asks the question as a sentence with both names linked", async () => {
    await renderPage(ok(result));
    const heading = screen.getByRole("heading", { level: 1 });
    expect(plain(heading)).toBe("Noisy ITSM v1 checked against Incident management");
    expect(hrefs(heading)).toEqual([
      ["Noisy ITSM v1", `/datasets/${result.dataset_id}`],
      ["Incident management", `/reference-models/${result.model.id}`],
    ]);
    expect(screen.queryByText(/earlier version/)).toBeNull();
  });

  it("gives the three verdicts with every denominator, zero counts included", async () => {
    await renderPage(ok(result));
    const verdicts = region("Verdicts");
    expect(plain(verdicts.querySelector("p")!)).toBe(
      "Of 100 cases, 100 have a completed activity and 0 have none. Of those 100: 53 conform. " +
        "27 deviate: 6 may be incomplete, 21 cannot be completed. 20 are undetermined: " +
        "20 because an order is not recorded, 0 because a limit was reached.",
    );
    expect(plain(verdicts)).toContain(WHAT_A_VERDICT_SAYS);
    // The cases with a completed activity are text: no list holds them alone.
    expect(hrefs(verdicts).map(([, href]) => href)).toEqual([
      `${base}/cases`,
      `${base}/cases?verdict=without_steps`,
      `${base}/cases?verdict=conforming`,
      `${base}/cases?verdict=deviating`,
      `${base}/cases?verdict=deviating&may_be_incomplete=true`,
      `${base}/cases?verdict=deviating&may_be_incomplete=false`,
      `${base}/cases?verdict=undetermined`,
      `${base}/cases?verdict=undetermined&reason=order`,
      `${base}/cases?verdict=undetermined&reason=limit`,
    ]);
  });

  it("sums both scopes of a limit, in a sentence whose links are named by their numbers", async () => {
    await renderPage(ok(limited));
    const paragraph = region("Verdicts").querySelector("p")!;
    // No replacing of white space: this is what a screen reader reads.
    expect(paragraph.textContent).toBe(
      "Of 100 cases, 100 have a completed activity and 0 have none. Of those 100: 53 conform. " +
        "21 deviate: 3 may be incomplete, 18 cannot be completed. 26 are undetermined: " +
        "10 because an order is not recorded, 16 because a limit was reached.",
    );
    const cases = `/conformance/${limited.id}/cases`;
    expect(hrefs(region("Verdicts"))).toEqual([
      ["100", cases],
      ["0", `${cases}?verdict=without_steps`],
      ["53", `${cases}?verdict=conforming`],
      ["21", `${cases}?verdict=deviating`],
      ["3", `${cases}?verdict=deviating&may_be_incomplete=true`],
      ["18", `${cases}?verdict=deviating&may_be_incomplete=false`],
      ["26", `${cases}?verdict=undetermined`],
      ["10", `${cases}?verdict=undetermined&reason=order`],
      ["16", `${cases}?verdict=undetermined&reason=limit`],
    ]);
    for (const link of [...within(region("Verdicts")).getAllByRole("link"), ...within(region("Fitness")).getAllByRole("link")]) {
      expect(link.getAttribute("aria-label")).toBeNull();
    }
  });

  it("states the rate over the decided cases and the range as two statements", async () => {
    await renderPage(ok(result));
    const lines = [...region("Fitness").querySelectorAll("p")].map(plain);
    expect(lines).toEqual([
      "Case fitness: 53 of 80 decided cases conform.",
      "Counting the 20 undetermined cases either way, between 53 and 73 of the 100 cases with a completed activity conform.",
      "Alignment fitness: 32 changes of at most 851 over the same 80 cases.",
    ]);
  });

  it("says nothing of what is not assessed or of limits where there is nothing to say", async () => {
    await renderPage(ok(result));
    expect(screen.queryByRole("region", { name: "What is not assessed" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Limits that were reached" })).toBeNull();
  });

  it("says each budget by scope, with its forms and cases linked", async () => {
    await renderPage(ok(limited));
    const limits = region("Limits that were reached");
    const id = `/conformance/${limited.id}`;
    expect(within(limits).getAllByRole("listitem").map(plain)).toEqual([
      "4 forms, with 9 cases, were not checked: the check of each needs more than the limit of 6 pairs.",
      "7 forms, with 7 cases, were not checked: the limit for all checks of this result (40 pairs) was used up before them.",
      "6 deviating forms, with 6 cases, have no listed deviations: the limit for all explanations of this result (600) was used up before them.",
    ]);
    expect(hrefs(limits).map(([, href]) => href)).toEqual([
      `${id}?reason=limit&limit_scope=form#forms`,
      `${id}/cases?reason=limit&limit_scope=form`,
      `${id}?reason=limit&limit_scope=result#forms`,
      `${id}/cases?reason=limit&limit_scope=result`,
      `${id}?not_listed=result#forms`,
      `${id}/cases?not_listed=result`,
    ]);
  });

  it("says which deviating cases alignment fitness leaves out", async () => {
    await renderPage(ok(limited));
    const fitness = region("Fitness");
    expect(plain(fitness)).toContain(
      "Alignment fitness: 19 changes of at most 717 over 68 cases." +
        "6 deviating cases are not counted: their deviations are not listed.",
    );
    expect(within(fitness).getByRole("link", { name: "6" }).getAttribute("href")).toBe(
      `/conformance/${limited.id}/cases?not_listed=result`,
    );
  });

  it("shows the sentence, then the range, where no case could be decided", async () => {
    await renderPage(ok(undecided));
    expect([...region("Fitness").querySelectorAll("p")].map(plain)).toEqual([
      "No case could be decided, so there is no fitness figure.",
      "Counting the 1 undetermined case either way, between 0 and 1 of the 1 case with a completed activity conforms.",
    ]);
  });

  it("states the rate and, apart from it, that no case is undetermined", async () => {
    await renderPage(ok(decided));
    expect([...region("Fitness").querySelectorAll("p")].map(plain)).toEqual([
      "Case fitness: 100 of 100 decided cases conform.",
      "No case is undetermined, so this is also the share of all cases with a completed activity.",
      "Alignment fitness: 0 changes of at most 936 over the same 100 cases.",
    ]);
    expect(plain(region("Verdicts"))).toContain("Of those 100: 100 conform. 0 deviate:");
  });

  it("says each thing that is not assessed, with its cases and activities linked", async () => {
    await renderPage(ok(populations));
    const base = `/conformance/${populations.id}`;
    const section = region("What is not assessed");
    expect(within(section).getAllByRole("listitem").map(plain)).toEqual([
      "1 case has no completed activity",
      "2 events are not steps: 1 schedule, 1 start, in 2 cases",
      "The model does not name 1 activity of the log",
      "The log never has 1 activity of the model",
    ]);
    expect(hrefs(section).map(([, href]) => href)).toEqual([
      `${base}/cases?verdict=without_steps`,
      `${base}/cases?with_other_events=true`,
      `${base}/activities?in_model=false`,
      `${base}/activities?in_log=false`,
    ]);
    expect(plain(region("Verdicts").querySelector("p")!)).toContain(
      "Of 3 cases, 2 have a completed activity and 1 has none. Of those 2: 1 conforms. 1 deviates:",
    );
    expect(within(region("Verdicts")).queryByRole("link", { name: "2" })).toBeNull();
  });

  it.each([
    [
      "the limit of one explanation alone",
      formOnly,
      [
        "Alignment fitness: 18 changes of at most 701 over 67 cases.",
        "13 deviating cases are not counted: their deviations are not listed.",
      ],
      [["13", "not_listed=form"]],
    ],
    [
      "both limits at once",
      bothScopes,
      [
        "Alignment fitness: 9 changes of at most 634 over 60 cases.",
        "20 deviating cases are not counted: their deviations are not listed " +
          "(13 for the limit of one explanation, 7 for the limit of all explanations).",
      ],
      [
        ["13", "not_listed=form"],
        ["7", "not_listed=result"],
      ],
    ],
  ])("says what alignment fitness leaves out for %s", async (_, recorded, alignment, links) => {
    await renderPage(ok(recorded));
    const fitness = region("Fitness");
    expect([...fitness.querySelectorAll("p")].map((line) => line.textContent)).toEqual([
      "Case fitness: 53 of 80 decided cases conform.",
      "Counting the 20 undetermined cases either way, between 53 and 73 of the 100 cases with a completed activity conform.",
      ...alignment,
    ]);
    const cases = `/conformance/${recorded.id}/cases`;
    expect(hrefs(fitness)).toEqual([
      ["53", `${cases}?verdict=conforming`],
      ["20", `${cases}?verdict=undetermined`],
      ...links.map(([value, query]) => [value, `${cases}?${query}`]),
    ]);
  });

  it("has no alignment figure where a case is decided and none is counted", async () => {
    await renderPage(ok(nobodyAligned));
    const fitness = region("Fitness");
    expect([...fitness.querySelectorAll("p")].map((line) => line.textContent)).toEqual([
      "Case fitness: 0 of 1 decided case conforms.",
      "No case is undetermined, so this is also the share of all cases with a completed activity.",
      "Alignment fitness has no figure: no case conforms, and the deviations of no deviating case are listed.",
      "1 deviating case is not counted: its deviations are not listed.",
    ]);
    const cases = `/conformance/${nobodyAligned.id}/cases`;
    expect(hrefs(fitness)).toEqual([
      ["0", `${cases}?verdict=conforming`],
      ["1", `${cases}?not_listed=form`],
    ]);
  });

  it("marks a result of an earlier version", async () => {
    await renderPage(ok(notCurrent));
    expect(screen.getByText(/from an earlier version of this code/)).toBeTruthy();
  });

  it("links above the forms table to each narrowing, with the number of forms the result stores", async () => {
    await renderPage(ok(result));
    const list = screen.getByRole("list", { name: "Narrow the forms" });
    expect(within(list).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "All forms: 34",
      "Conforming: 6",
      "Deviating: 22",
      "Deviating, may be incomplete: 4",
      "Deviating, cannot be completed: 18",
      "Undetermined: 6",
      "Undetermined, order not recorded: 6",
      "Undetermined, not checked: 0",
    ]);
    // Here no sentence gives the meaning: the label is part of the link.
    expect(within(list).getAllByRole("link").map((link) => link.textContent)).toEqual(
      within(list).getAllByRole("listitem").map((item) => item.textContent),
    );
    const at = `/conformance/${result.id}`;
    expect(hrefs(list).map(([, href]) => href)).toEqual([
      `${at}#forms`,
      `${at}?verdict=conforming#forms`,
      `${at}?verdict=deviating#forms`,
      `${at}?verdict=deviating&may_be_incomplete=true#forms`,
      `${at}?verdict=deviating&may_be_incomplete=false#forms`,
      `${at}?verdict=undetermined#forms`,
      `${at}?verdict=undetermined&reason=order#forms`,
      `${at}?verdict=undetermined&reason=limit#forms`,
    ]);
    expect(within(list).getAllByRole("link")[0]!.getAttribute("aria-current")).toBe("page");
    expect(vi.mocked(callApi).mock.calls[0]![0]).toBe(`/api/v1/conformance-results/${result.id}/forms?limit=50`);
    expect(screen.getByRole("link", { name: "Deviations by activity" }).getAttribute("href")).toBe(`${at}/activities`);
  });

  it("sums the forms not checked over both scopes", async () => {
    await renderPage(ok(limited));
    const list = screen.getByRole("list", { name: "Narrow the forms" });
    const notChecked = limited.verdicts.undetermined.limit_form.forms + limited.verdicts.undetermined.limit_result.forms;
    expect(notChecked).toBe(11);
    expect(within(list).getAllByRole("listitem").at(-1)!.textContent).toBe("Undetermined, not checked: 11");
  });

  it("lists each form with its line, verdict, cases and deviations", async () => {
    await renderPage(ok(result));
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    const cells = (row: HTMLElement) => [...row.children].map((cell) => cell.textContent);
    expect(cells(rows[1]!)).toEqual([
      "Form27",
      "Register incidentCategoriseAssign to groupResolveClose",
      "Conforming",
      "Cases30",
      "",
    ]);
    expect(cells(rows[2]!)).toEqual([
      "Form15",
      "Categorise + Register incident at the same instantAssign to groupResolveClose",
      "Undetermined, order not recorded",
      "Cases10",
      "",
    ]);
    expect(cells(rows[8]!)[2]).toBe("Deviating, may be incomplete");
    expect(cells(rows[9]!)[2]).toBe("Deviating, cannot be completed");
    const at = `/conformance/${result.id}`;
    expect(hrefs(rows[8]!)).toEqual([
      ["26", `${at}/forms/26`],
      ["3", `${at}/cases?form=26`],
      ["1", `${at}/forms/26#alignment`],
    ]);
    expect(screen.getAllByText(STEPS_AT_ONE_INSTANT)).toHaveLength(1);
  });

  it("narrows the forms by the address, and loads none when it cannot be read", async () => {
    await renderPage(ok(result), undefined, { verdict: "deviating", may_be_incomplete: "true" });
    expect(vi.mocked(callApi).mock.calls[0]![0]).toBe(
      `/api/v1/conformance-results/${result.id}/forms?verdict=deviating&may_be_incomplete=true&limit=50`,
    );
    const current = screen.getByRole("list", { name: "Narrow the forms" }).querySelector("[aria-current]")!;
    expect(current.textContent).toBe("Deviating, may be incomplete: 4");
    cleanup();
    vi.mocked(callApi).mockClear();
    await renderPage(ok(result), undefined, { verdict: "secret", reason: "order" });
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct verdict");
    expect(callApi).not.toHaveBeenCalled();
  });

  it("lists the forms that both limits left unchecked, each with its scope", async () => {
    vi.mocked(callApi).mockResolvedValue(reasonLimit);
    await renderPage(ok(smallBudgets), undefined, { verdict: "undetermined", reason: "limit" });
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    expect(rows.slice(1).map((row) => row.children[2]!.textContent)).toEqual([
      ...Array(4).fill("Undetermined, not checked: limit for one form"),
      ...Array(7).fill("Undetermined, not checked: limit for all checks"),
    ]);
    const current = screen.getByRole("list", { name: "Narrow the forms" }).querySelector("[aria-current]")!;
    expect(current.textContent).toBe("Undetermined, not checked: 11");
  });

  it("asks for the next forms with the cursor of the page before, and keeps the order", async () => {
    vi.mocked(callApi).mockImplementation((async (path: string) =>
      path.includes("cursor=cursor") ? secondForms : forms) as typeof callApi);
    await renderPage(ok(result));
    await userEvent.click(await screen.findByRole("button", { name: "Load 50 more" }));
    expect(await screen.findByText("20 shown")).toBeTruthy();
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.slice(1).map((row) => row.querySelector("th a")!.textContent)).toEqual(
      [...forms.items, ...secondForms.items].map((form) => String(form.number)),
    );
    const list = `/api/v1/conformance-results/${result.id}/forms?limit=50`;
    expect(vi.mocked(callApi).mock.calls.map(([path]) => path)).toEqual([list, `${list}&cursor=cursor`]);
  });

  it.each([
    [{ verdict: "conforming", limit_scope: "form" }, "verdict and limit scope"],
    [{ verdict: "deviating", not_listed: "form", may_be_incomplete: "true" }, "verdict and mark and not listed"],
    [{ verdict: "without_steps" }, "verdict"],
  ] as [Record<string, string>, string][])(
    "loads no forms and prints no limit line for %o",
    async (query, controls) => {
      await renderPage(ok(limited), undefined, query);
      expect(screen.getByRole("alert").textContent).toBe(`This address cannot be read. Correct ${controls}`);
      expect(screen.queryByText(/forms.*limit for/)).toBeNull();
      expect(callApi).not.toHaveBeenCalled();
    },
  );

  it("says the scope of a limit that the forms were narrowed to", async () => {
    await renderPage(ok(limited), undefined, { not_listed: "result" });
    expect(
      screen.getByText("Deviating forms whose deviations are not listed: limit for all explanations"),
    ).toBeTruthy();
    cleanup();
    await renderPage(ok(limited), undefined, { not_listed: "form" });
    expect(screen.getByText("Deviating forms whose deviations are not listed: limit for one explanation")).toBeTruthy();
    cleanup();
    await renderPage(ok(limited), undefined, { reason: "limit", limit_scope: "form" });
    expect(screen.getByText("Undetermined forms: not checked, limit for one form")).toBeTruthy();
    cleanup();
    await renderPage(ok(limited), undefined, { reason: "limit", limit_scope: "result" });
    expect(screen.getByText("Undetermined forms: not checked, limit for all checks")).toBeTruthy();
  });

  it("shows a message while the API is unavailable, and is not found for a deleted dataset", async () => {
    await renderPage({ kind: "unreachable" });
    expect(screen.getByText("The result cannot be shown while the API is unavailable")).toBeTruthy();
    cleanup();
    await expect(renderPage(ok(result), { kind: "not_found" })).rejects.toThrow("not found");
    await expect(renderPage({ kind: "not_found" })).rejects.toThrow("not found");
  });
});
