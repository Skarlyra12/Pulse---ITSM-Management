/**
 * The pages behind a result: one form, activities, cases and one case, with the recorded
 * answers. An answer that one test composes from a recorded one says so where it does.
 */
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import ActivitiesPage from "@/app/conformance/[id]/activities/page";
import CasePage from "@/app/conformance/[id]/case/page";
import CasesPage from "@/app/conformance/[id]/cases/page";
import FormPage from "@/app/conformance/[id]/forms/[number]/page";
import { CaseDeviations } from "@/components/conformance/CaseDeviations";
import { AlignmentLine } from "@/components/conformance/FormLine";
import { apiGet } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import {
  deviationSentences,
  notListedSentence,
  ONE_EXPLANATION,
  SHARED_INSTANT,
  STEPS_AT_ONE_INSTANT,
  verdictLabel,
  verdictSentences,
  WHAT_A_VERDICT_SAYS,
} from "@/lib/conformance";
import populationActivities from "@/test/conformance/activities-populations.json";
import activities from "@/test/conformance/activities.json";
import limitForm from "@/test/conformance/cases-limit-form.json";
import limitResult from "@/test/conformance/cases-limit-result.json";
import secondCases from "@/test/conformance/cases-second-page.json";
import conformingSteps from "@/test/conformance/form-conforming-steps.json";
import conformingForm from "@/test/conformance/form-conforming.json";
import missingBetweenAlignment from "@/test/conformance/form-missing-between-alignment.json";
import missingBetweenDeviations from "@/test/conformance/form-missing-between-deviations.json";
import missingBetweenSteps from "@/test/conformance/form-missing-between-steps.json";
import missingBetween from "@/test/conformance/form-missing-between.json";
import missingFirstAlignment from "@/test/conformance/form-missing-first-alignment.json";
import missingFirstDeviations from "@/test/conformance/form-missing-first-deviations.json";
import missingFirstSteps from "@/test/conformance/form-missing-first-steps.json";
import missingFirst from "@/test/conformance/form-missing-first.json";
import missingLastAlignment from "@/test/conformance/form-missing-last-alignment.json";
import missingLastDeviations from "@/test/conformance/form-missing-last-deviations.json";
import missingLastSteps from "@/test/conformance/form-missing-last-steps.json";
import missingLast from "@/test/conformance/form-missing-last.json";
import withinAlignment from "@/test/conformance/form-missing-within-instant-alignment.json";
import withinDeviations from "@/test/conformance/form-missing-within-instant-deviations.json";
import withinSteps from "@/test/conformance/form-missing-within-instant-steps.json";
import within1 from "@/test/conformance/form-missing-within-instant.json";
import formOverOne from "@/test/conformance/form-not-listed-form.json";
import repeatedAlignment from "@/test/conformance/form-repeated-extra-alignment.json";
import repeatedDeviations from "@/test/conformance/form-repeated-extra-deviations.json";
import repeatedSteps from "@/test/conformance/form-repeated-extra-steps.json";
import repeated from "@/test/conformance/form-repeated-extra.json";
import uncheckedForm from "@/test/conformance/form-unchecked-form.json";
import uncheckedResult from "@/test/conformance/form-unchecked-result.json";
import orderSteps from "@/test/conformance/form-undetermined-order-steps.json";
import orderForm from "@/test/conformance/form-undetermined-order.json";
import populations from "@/test/conformance/result-populations.json";
import smallBudgets from "@/test/conformance/result-small-budgets.json";
import caseDeviations from "@/test/conformance/case-deviations.json";
import caseUnknown from "@/test/conformance/case-unknown.json";
import oneCase from "@/test/conformance/case.json";
import firstCases from "@/test/conformance/cases-first-page.json";
import withOther from "@/test/conformance/cases-with-other-events.json";
import alignment from "@/test/conformance/form-deviating-alignment.json";
import steps from "@/test/conformance/form-deviating-steps.json";
import deviatingForm from "@/test/conformance/form-deviating.json";
import notListedForm from "@/test/conformance/form-not-listed.json";
import severalAlignment from "@/test/conformance/form-several-orders-alignment.json";
import severalSteps from "@/test/conformance/form-several-orders-steps.json";
import severalForm from "@/test/conformance/form-several-orders.json";
import tight from "@/test/conformance/result-not-listed-both.json";
import result from "@/test/conformance/result.json";

vi.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("not found");
  },
}));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });
const base = `/api/v1/conformance-results/${result.id}`;
const at = `/conformance/${result.id}`;
// The platform's own 503 shape is constructed here, as in the variant pages' tests.
const down = new ApiProblem(503, "Query timeout", undefined, "about:blank", "r");

const plain = (element: Element) => element.textContent!.replace(/\s+/g, " ").trim();
const hrefs = (element: HTMLElement) =>
  within(element)
    .queryAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
const region = (name: string) => screen.getByRole("region", { name });
const items = (name: string) => within(screen.getByRole("list", { name })).getAllByRole("listitem").map(plain);

/** Each address is answered exactly: a wrong one is left unreachable. */
function answer(server: Record<string, unknown>, client: Record<string, unknown> = {}) {
  vi.mocked(apiGet).mockImplementation((async (path: string) =>
    path in server ? ok(server[path]) : { kind: "unreachable" }) as typeof apiGet);
  vi.mocked(callApi).mockImplementation((async (path: string) => {
    if (path in client) return client[path];
    throw down;
  }) as typeof callApi);
}

const params = <T,>(value: T) => Promise.resolve(value);

describe("one form", () => {
  const show = async (form: { number: number }, client: Record<string, unknown>, of: unknown = result) => {
    const path = `${base}/forms/${form.number}`;
    answer({ [base]: of, [path]: form }, client);
    render(await FormPage({ params: params({ id: result.id, number: String(form.number) }) }));
  };
  const lists = (number: number, stepsPage: unknown, moves: unknown) => ({
    [`${base}/forms/${number}/steps?limit=200`]: stepsPage,
    [`${base}/forms/${number}/alignment?limit=500`]: moves,
  });

  it("says the verdict, the cases, the steps and one alignment of a deviating form", async () => {
    await show(deviatingForm, lists(26, steps, alignment));
    expect([...region("Form 26").querySelectorAll(":scope > div > p")].map(plain)).toEqual([
      "Deviating, may be incomplete",
      "No order that the log allows for this case is a run of the model.",
      "In at least one order that the log allows, the steps so far are the beginning of a run of the model, " +
        "but no order reaches an end of it. The case may be unfinished, or its last steps may be missing.",
      "3 cases have this form.",
    ]);
    expect(hrefs(region("Form 26"))).toContainEqual(["3", `${at}/cases?form=26`]);
    await screen.findByRole("list", { name: "Alignment of form 26" });
    expect(items("Steps of form 26")).toEqual(["Register incident", "Categorise", "Assign to group", "Resolve"]);
    expect(items("Alignment of form 26")).toEqual([
      "Register incident",
      "Categorise",
      "Assign to group",
      "Resolve",
      "missing: Close",
    ]);
    expect(items("Deviations of form 26")).toEqual(["missing: Close, after Resolve, at the end"]);
    const section = region("Alignment");
    expect(plain(section)).toContain("At least 1 change separates these cases from the model.");
    expect(within(section).getByText(ONE_EXPLANATION)).toBeTruthy();
    expect(screen.queryByText(SHARED_INSTANT)).toBeNull();
    expect(screen.queryByText(STEPS_AT_ONE_INSTANT)).toBeNull();
    expect(screen.queryByText(/several possible orders/)).toBeNull();
  });

  it("keeps the steps of one instant together and says that their order is not explained", async () => {
    await show(severalForm, lists(1, severalSteps, severalAlignment));
    await screen.findByRole("list", { name: "Alignment of form 1" });
    expect(items("Steps of form 1")).toEqual([
      "Assign to group + Register incident at the same instant",
      "Categorise",
      "Resolve",
      "Close",
    ]);
    expect(items("Alignment of form 1")).toEqual([
      "extra: Assign to group + Register incident at the same instant",
      "Categorise",
      "missing: Assign to group",
      "Resolve",
      "Close",
    ]);
    expect(items("Deviations of form 1")).toEqual([
      "extra: Assign to group",
      "missing: Assign to group, between Categorise and Resolve",
    ]);
    expect(screen.getByText("This form has several possible orders. The check counted 2 pairs.")).toBeTruthy();
    expect(screen.getByText(STEPS_AT_ONE_INSTANT)).toBeTruthy();
    expect(screen.getByText(ONE_EXPLANATION)).toBeTruthy();
    expect(screen.getByText(SHARED_INSTANT)).toBeTruthy();
    expect(plain(region("Alignment"))).toContain("At least 2 changes separate these cases from the model.");
  });

  it.each([
    ["all explanations", notListedForm, smallBudgets, "the limit for all explanations of this result (600) was used up."],
    ["one explanation", formOverOne, tight, "this form is larger than the limit for one explanation (60)."],
  ])("says that the limit of %s left a form without an alignment, and asks for none", async (_, form, of, why) => {
    await show(form, {}, of);
    expect(plain(region("Alignment"))).toBe(`AlignmentDeviating. Its deviations are not listed: ${why}`);
    expect(vi.mocked(callApi).mock.calls.map(([path]) => path)).toEqual([
      `${base}/forms/${form.number}/steps?limit=200`,
    ]);
  });

  const headParagraphs = (number: number) =>
    [...region(`Form ${number}`).querySelectorAll(":scope > div > p")].map(plain);

  it("says that a form conforms, and shows no alignment", async () => {
    await show(conformingForm, { [`${base}/forms/27/steps?limit=200`]: conformingSteps });
    expect(headParagraphs(27)).toEqual([
      "Conforming",
      "Every order that the log allows for this case is a run of the model.",
      "30 cases have this form.",
    ]);
    await screen.findByRole("list", { name: "Steps of form 27" });
    expect(items("Steps of form 27")).toEqual(["Register incident", "Categorise", "Assign to group", "Resolve", "Close"]);
    expect(screen.queryByRole("region", { name: "Alignment" })).toBeNull();
    expect(screen.queryByText(STEPS_AT_ONE_INSTANT)).toBeNull();
  });

  it("says why the log does not decide a form whose order is not recorded", async () => {
    await show(orderForm, { [`${base}/forms/15/steps?limit=200`]: orderSteps });
    expect(headParagraphs(15)).toEqual([
      "Undetermined, order not recorded",
      "The log does not decide.",
      "Some orders of its same-instant steps are runs of the model and others are not. " +
        "The log does not record which order it was.",
      "10 cases have this form.",
      "This form has several possible orders. The check counted 6 pairs.",
    ]);
    await screen.findByRole("list", { name: "Steps of form 15" });
    expect(items("Steps of form 15")[0]).toBe("Categorise + Register incident at the same instant");
    expect(screen.queryByRole("region", { name: "Alignment" })).toBeNull();
  });

  it.each([
    [
      "one form",
      uncheckedForm,
      "Undetermined, not checked: limit for one form",
      "The check of this form's orders needs more than the limit of 6 pairs.",
    ],
    [
      "all checks",
      uncheckedResult,
      "Undetermined, not checked: limit for all checks",
      "The limit for all checks of this result (40 pairs) was used up before this form.",
    ],
  ])("says that the limit of %s left a form unchecked", async (_, form, label, why) => {
    await show(form, {}, smallBudgets);
    expect(headParagraphs(form.number).slice(0, 3)).toEqual([label, "The log does not decide.", why]);
    expect(screen.queryByRole("region", { name: "Alignment" })).toBeNull();
  });

  // The recorded forms of the last five are shown beside the recorded result of the noisy
  // log; the last one comes from a log that the API's test builds.
  it.each([
    [
      "before the first step",
      [missingFirst, missingFirstSteps, missingFirstAlignment, missingFirstDeviations],
      "missing: Register incident, before Categorise, at the start",
      "missing: Register incident, before record 1",
    ],
    [
      "between two steps",
      [missingBetween, missingBetweenSteps, missingBetweenAlignment, missingBetweenDeviations],
      "missing: Resolve, between Assign to group and Close",
      "missing: Resolve, between record 257 and record 258",
    ],
    [
      "after the last step",
      [missingLast, missingLastSteps, missingLastAlignment, missingLastDeviations],
      "missing: Close, after Resolve, at the end",
      "missing: Close, after record 75",
    ],
    [
      "as the second of two",
      [repeated, repeatedSteps, repeatedAlignment, repeatedDeviations],
      "extra: the second Close",
      "extra: Close, record 298",
    ],
    [
      "inside one instant",
      [within1, withinSteps, withinAlignment, withinDeviations],
      "missing: Check, among Close + Open",
      "missing: Check, between record 1 and record 2",
    ],
  ] as const)("names a deviation %s, on the form and on the case", async (_, recorded, onForm, onCase) => {
    const [form, formSteps, moves, deviations] = recorded;
    const shared = form.instants.some((size) => size > 1);
    await show(form, lists(form.number, formSteps, moves));
    await screen.findByRole("list", { name: `Alignment of form ${form.number}` });
    expect(items(`Deviations of form ${form.number}`)).toEqual([onForm]);
    expect(screen.getByText(ONE_EXPLANATION)).toBeTruthy();
    expect(screen.queryByText(SHARED_INSTANT) !== null).toBe(shared);
    if (shared) {
      expect(items(`Alignment of form ${form.number}`)).toEqual([
        "Close + Open + missing: Check at the same instant",
      ]);
    }
    cleanup();
    answer({}, { "/d?limit=100": deviations });
    render(<CaseDeviations path="/d" shared={shared} />);
    await screen.findByRole("list", { name: "Deviations of this case" });
    expect(items("Deviations of this case")).toEqual([onCase]);
    expect(screen.getByText(ONE_EXPLANATION)).toBeTruthy();
    expect(screen.queryByText(SHARED_INSTANT) !== null).toBe(shared);
  });

  it("says that the steps did not load, and that the alignment did not", async () => {
    await show(deviatingForm, {});
    expect(await screen.findByText("The steps could not be loaded: Query timeout")).toBeTruthy();
    expect(screen.getByText("The alignment could not be loaded: Query timeout")).toBeTruthy();
  });

  it("is not found when the result or the form is gone", async () => {
    vi.mocked(apiGet).mockResolvedValue({ kind: "not_found" });
    await expect(FormPage({ params: params({ id: "r", number: "1" }) })).rejects.toThrow("not found");
  });
});

describe("the activities of a result", () => {
  const show = async (query: Record<string, string | string[]> = {}, search = "") => {
    answer({ [base]: result }, { [`${base}/activities?${search}limit=100`]: activities });
    render(await ActivitiesPage({ params: params({ id: result.id }), searchParams: params(query) }));
  };

  it("gives each activity's steps and deviations, with the cases linked", async () => {
    await show();
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(9);
    expect([...rows[1]!.children].map((cell) => cell.textContent)).toEqual([
      "Assign to group",
      "100",
      "2",
      "2",
      "2",
      "2",
      "",
    ]);
    expect(hrefs(rows[3]!)).toEqual([
      ["4", `${at}/cases?activity=Close&kind=extra`],
      ["7", `${at}/cases?activity=Close&kind=missing`],
    ]);
    expect(screen.getByText("Counted over the deviating cases whose deviations are listed.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Show all activities" })).toBeNull();
  });

  it("notes what the model does not name and what the log never has", async () => {
    const path = `/api/v1/conformance-results/${populations.id}`;
    answer({ [path]: populations }, { [`${path}/activities?limit=100`]: populationActivities });
    render(await ActivitiesPage({ params: params({ id: populations.id }), searchParams: params({}) }));
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    expect(rows.slice(1).map((line) => [line.firstElementChild!.textContent, line.lastElementChild!.textContent])).toEqual([
      ["Close", ""],
      ["Escalate", "never in the log"],
      ["Open", ""],
      ["Review", "not in the model"],
      ["Work", ""],
    ]);
  });

  it("narrows by the address and says so", async () => {
    await show({ in_model: "false" }, "in_model=false&");
    expect(screen.getByText("Activities of the log that the model does not name")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Show all activities" }).getAttribute("href")).toBe(`${at}/activities`);
    expect(await screen.findByRole("table")).toBeTruthy();
  });

  it("loads nothing for an address it cannot read", async () => {
    await show({ in_log: "private" });
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct in log");
    expect(callApi).not.toHaveBeenCalled();
  });

  it("says that the list did not load, and shows no empty table", async () => {
    answer({ [base]: result });
    render(await ActivitiesPage({ params: params({ id: result.id }), searchParams: params({}) }));
    expect(await screen.findByText("The activities could not be loaded: Query timeout")).toBeTruthy();
    expect(screen.queryByText("No activities")).toBeNull();
  });
});

describe("the cases of a result", () => {
  const show = async (query: Record<string, string | string[]> = {}, search = "", page: unknown = firstCases) => {
    answer({ [base]: result }, { [`${base}/cases?${search}limit=100`]: page });
    render(await CasesPage({ params: params({ id: result.id }), searchParams: params(query) }));
  };

  it("lists each case with its verdict, deviations and line", async () => {
    await show();
    const table = await screen.findByRole("table");
    const first = firstCases.items[0]!;
    const row = within(table).getAllByRole("row")[1]!;
    expect(row.children[0]!.textContent).toBe(first.case_id);
    expect(row.children[1]!.textContent).toBe(verdictLabel(first as never));
    expect(within(row).getByRole("link", { name: first.case_id }).getAttribute("href")).toBe(
      `${at}/case?case=${first.case_id}`,
    );
    expect(screen.getByText("All cases")).toBeTruthy();
  });

  it("asks for the next page with the cursor of the one before, and keeps the order", async () => {
    answer(
      { [base]: result },
      { [`${base}/cases?limit=100`]: firstCases, [`${base}/cases?limit=100&cursor=cursor`]: secondCases },
    );
    render(await CasesPage({ params: params({ id: result.id }), searchParams: params({}) }));
    await userEvent.click(await screen.findByRole("button", { name: "Load 100 more" }));
    expect(await screen.findByText("20 shown")).toBeTruthy();
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.slice(1).map((line) => line.firstElementChild!.textContent)).toEqual(
      [...firstCases.items, ...secondCases.items].map((item) => item.case_id),
    );
    expect(vi.mocked(callApi).mock.calls.map(([path]) => path)).toEqual([
      `${base}/cases?limit=100`,
      `${base}/cases?limit=100&cursor=cursor`,
    ]);
  });

  it.each([
    ["form", limitForm, 9, "Undetermined, not checked: limit for one form"],
    ["result", limitResult, 7, "Undetermined, not checked: limit for all checks"],
  ] as const)("lists the cases that the limit of the %s left unchecked", async (scope, page, cases, label) => {
    const path = `/api/v1/conformance-results/${smallBudgets.id}`;
    answer({ [path]: smallBudgets }, { [`${path}/cases?reason=limit&limit_scope=${scope}&limit=100`]: page });
    render(
      await CasesPage({
        params: params({ id: smallBudgets.id }),
        searchParams: params({ reason: "limit", limit_scope: scope }),
      }),
    );
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    expect(rows.slice(1).map((line) => line.children[1]!.textContent)).toEqual(Array(cases).fill(label));
  });

  it("shows a case without a step as not assessed", async () => {
    await show({ with_other_events: "true" }, "with_other_events=true&", withOther);
    const rows = within(await screen.findByRole("table")).getAllByRole("row");
    expect([...rows[2]!.children].map((cell) => cell.textContent)).toEqual(["3", "Not assessed", "", ""]);
  });

  it.each([
    [{ verdict: "conforming" }, "Conforming cases"],
    [{ verdict: "deviating" }, "Deviating cases"],
    [{ verdict: "undetermined" }, "Undetermined cases"],
    [{ verdict: "deviating", may_be_incomplete: "true" }, "Deviating cases that may be incomplete"],
    [{ verdict: "deviating", may_be_incomplete: "false" }, "Deviating cases that cannot be completed"],
    [{ verdict: "undetermined", reason: "order" }, "Undetermined cases: order not recorded"],
    [{ reason: "limit" }, "Undetermined cases: not checked"],
    [{ reason: "limit", limit_scope: "form" }, "Undetermined cases: not checked, limit for one form"],
    [{ reason: "limit", limit_scope: "result" }, "Undetermined cases: not checked, limit for all checks"],
    [{ verdict: "without_steps" }, "Cases without a completed activity"],
    [{ not_listed: "form" }, "Deviating cases whose deviations are not listed: limit for one explanation"],
    [{ not_listed: "result" }, "Deviating cases whose deviations are not listed: limit for all explanations"],
    [{ with_other_events: "true" }, "Cases with events that are not completed activities"],
    [{ form: "26" }, "Cases of form 26"],
    [{ activity: "Resolve", kind: "extra" }, "Cases with an extra Resolve"],
    [{ activity: "Close", kind: "missing" }, "Cases with a missing Close"],
    [{ verdict: "deviating", form: "26" }, "Deviating cases of form 26"],
  ] as [Record<string, string>, string][])("says the narrowing %o in one sentence", async (query, said) => {
    await show(query, `${new URLSearchParams(query)}&`);
    expect(screen.getByText(said)).toBeTruthy();
    expect(await screen.findByRole("table")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Show all cases" }).getAttribute("href")).toBe(`${at}/cases`);
  });

  it.each([
    [{ activity: "private" }, "kind"],
    [{ kind: "extra" }, "activity"],
    [{ form: "private" }, "form"],
    [{ verdict: ["a", "b"] }, "verdict"],
  ] as [Record<string, string | string[]>, string][])(
    "loads nothing for %o, and does not repeat it",
    async (query, control) => {
      await show(query);
      expect(screen.getByRole("alert").textContent).toBe(`This address cannot be read. Correct ${control}`);
      expect(callApi).not.toHaveBeenCalled();
    },
  );

  it("says that there are none only when the list loaded empty", async () => {
    await show({ form: "99" }, "form=99&", caseUnknown);
    expect(await screen.findByText("No cases")).toBeTruthy();
    cleanup();
    await show({ form: "98" }, "form=1&");
    expect(await screen.findByText("The cases could not be loaded: Query timeout")).toBeTruthy();
    expect(screen.queryByText("No cases")).toBeNull();
  });
});

describe("one case", () => {
  const id = oneCase.items[0]!.case_id;
  const show = async (row: unknown, deviations: unknown = caseDeviations, of: unknown = result, asked = id) => {
    answer(
      { [base]: of, [`${base}/cases?case_id=${asked}`]: row },
      { [`${base}/deviations?case_id=${asked}&limit=100`]: deviations },
    );
    render(await CasePage({ params: params({ id: result.id }), searchParams: params({ case: asked }) }));
  };

  it("gives the verdict, its sentence, the form and each deviation with its records", async () => {
    await show(oneCase);
    const head = region(`Case ${id}`);
    expect([...head.querySelectorAll(":scope > div > p")].map(plain)).toEqual([
      "Deviating, cannot be completed",
      "No order that the log allows for this case is a run of the model.",
      "In no order that the log allows are the recorded steps the beginning of a run of the model, whatever comes later.",
    ]);
    expect(within(head).getByText(WHAT_A_VERDICT_SAYS)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Events of this case" }).getAttribute("href")).toBe(
      `/datasets/${result.dataset_id}?case=${id}#events`,
    );
    expect(screen.getByRole("link", { name: "30" }).getAttribute("href")).toBe(`${at}/forms/30`);
    expect(await screen.findByRole("list", { name: "Deviations of this case" })).toBeTruthy();
    expect(items("Deviations of this case")).toEqual([
      "extra: Categorise, record 22",
      "missing: Resolve, between record 23 and record 24",
    ]);
    expect(screen.getByText(ONE_EXPLANATION)).toBeTruthy();
    expect(screen.queryByText(SHARED_INSTANT)).toBeNull();
    expect(screen.queryByText(/completed activit/)).toBeNull();
  });

  it("says how many events are not part of the check", async () => {
    const [deviating, unassessed] = withOther.items;
    await show({ items: [deviating], next_cursor: null }, caseUnknown, result, "2");
    expect(screen.getByText("1 of its events is not a completed activity and is not part of the check.")).toBeTruthy();
    cleanup();
    await show({ items: [unassessed], next_cursor: null }, caseUnknown, result, "3");
    expect(screen.getByText("Not assessed")).toBeTruthy();
    expect(screen.getByText("This case has no completed activity.")).toBeTruthy();
    expect(screen.queryByText(WHAT_A_VERDICT_SAYS)).toBeNull();
    expect(screen.queryByRole("region", { name: "Deviations" })).toBeNull();
  });

  it("says that the result has no such case, without repeating the ID", async () => {
    await show(caseUnknown, caseUnknown, result, "private");
    expect(screen.getByText("This result has no such case")).toBeTruthy();
    expect(document.body.textContent).not.toContain("private");
  });

  it("asks for nothing when the address names no case", async () => {
    answer({ [base]: result });
    render(await CasePage({ params: params({ id: result.id }), searchParams: params({ case: ["a", "b"] }) }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct case");
    expect(apiGet).toHaveBeenCalledTimes(1);
  });

  it("marks a result of an earlier version", async () => {
    await show(oneCase, caseDeviations, { ...result, current: false });
    expect(screen.getByText(/from an earlier version of this code/)).toBeTruthy();
  });
});

describe("the words of a verdict", () => {
  const check = { per_form: 6, per_result: 40 };
  const none = { reason: null, limit_scope: null, may_be_incomplete: null };

  it("says each verdict and reason, a limit with its scope", () => {
    expect(verdictSentences({ ...none, verdict: "conforming" }, check)).toEqual([
      "Every order that the log allows for this case is a run of the model.",
    ]);
    const undetermined = { ...none, verdict: "undetermined" as const };
    expect(verdictSentences({ ...undetermined, reason: "order" }, check)).toEqual([
      "The log does not decide.",
      "Some orders of its same-instant steps are runs of the model and others are not. " +
        "The log does not record which order it was.",
    ]);
    const limit = { ...undetermined, reason: "limit" as const };
    expect(verdictSentences({ ...limit, limit_scope: "form" }, check)[1]).toBe(
      "The check of this form's orders needs more than the limit of 6 pairs.",
    );
    expect(verdictSentences({ ...limit, limit_scope: "result" }, check)[1]).toBe(
      "The limit for all checks of this result (40 pairs) was used up before this form.",
    );
    expect(verdictLabel({ ...limit, limit_scope: "form" })).toBe("Undetermined, not checked: limit for one form");
    expect(verdictLabel({ ...limit, limit_scope: "result" })).toBe("Undetermined, not checked: limit for all checks");
    expect(notListedSentence("form", { per_form: 60, per_result: 150 })).toBe(
      "Deviating. Its deviations are not listed: this form is larger than the limit for one explanation (60).",
    );
  });

  // Moves written by hand for the rules of the two functions that no recorded alignment
  // reaches: the ordinals to the tenth, a neighbour of two steps beside the ends, a second
  // page, and an instant that moves cross.
  const move = (place: number, kind: "synchronous" | "extra" | "missing", activity: string, instant: number | null) => ({
    place,
    kind,
    activity,
    instant,
  });
  const words = (moves: ReturnType<typeof move>[], complete = true) =>
    deviationSentences(moves, complete).map((found) => found.words);

  it("places a missing step and names a repeated one by its ordinal", () => {
    expect(
      words([
        move(1, "missing", "Open", null),
        move(2, "synchronous", "Resolve", 1),
        move(3, "extra", "Resolve", 2),
      ]),
    ).toEqual(["missing: Open, before Resolve, at the start", "extra: the second Resolve"]);
    const ten = Array.from({ length: 10 }, (_, index) => move(index + 1, "extra", "Work", index + 1));
    expect(words(ten).slice(8)).toEqual(["extra: the ninth Work", "extra: the 10th Work"]);
  });

  it("names a neighbour as its whole instant, in name order", () => {
    expect(
      words([
        move(1, "missing", "X", null),
        move(2, "synchronous", "B", 1),
        move(3, "synchronous", "A", 1),
        move(4, "missing", "Y", null),
        move(5, "synchronous", "C", 2),
        move(6, "missing", "Z", null),
      ]),
    ).toEqual([
      "missing: X, before A + B, at the start",
      "missing: Y, between A + B and C",
      "missing: Z, after C, at the end",
    ]);
    expect(
      words([move(1, "synchronous", "B", 1), move(2, "missing", "X", null), move(3, "synchronous", "A", 1)]),
    ).toEqual(["missing: X, among A + B"]);
  });

  it("waits for the next page before it places a step", () => {
    expect(words([move(1, "synchronous", "Resolve", 1), move(2, "missing", "Close", null)], false)).toEqual([]);
  });

  it("never splits an instant in the alignment line", () => {
    render(
      <AlignmentLine
        label="Line"
        moves={[
          move(1, "synchronous", "B", 1),
          move(2, "missing", "X", null),
          move(3, "extra", "A", 1),
          move(4, "missing", "Y", null),
          move(5, "synchronous", "C", 2),
        ]}
      />,
    );
    expect(items("Line")).toEqual(["extra: A + B + missing: X at the same instant", "missing: Y", "C"]);
  });
});
