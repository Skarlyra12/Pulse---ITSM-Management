/** The pages of rules, evaluations and jobs, over the recorded answers. */
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import OrganizationJobPage from "@/app/organization-jobs/[id]/page";
import RulePage from "@/app/sla-rules/[id]/page";
import RulesPage from "@/app/sla-rules/page";
import EvaluationCasesPage from "@/app/sla/[id]/cases/page";
import EvaluationPage from "@/app/sla/[id]/page";
import { RequestOrganization } from "@/app/datasets/[id]/RequestOrganization";
import { RequestSla } from "@/app/datasets/[id]/RequestSla";
import { apiGet, type OrganizationJob, type SlaRule } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { HOW_TIME_IS_COUNTED, RULE_HELP, WHAT_A_VERDICT_SAYS } from "@/lib/organization";
import completedAnalysis from "@/test/organization/analysis-job-completed.json";
import failedAnalysis from "@/test/organization/analysis-job-failed.json";
import pendingAnalysis from "@/test/organization/analysis-job-pending.json";
import tooLarge from "@/test/organization/analysis-dataset-too-large.json";
import applicabilityCases from "@/test/organization/evaluation-applicability-cases.json";
import atStartCases from "@/test/organization/evaluation-end-at-start-instant-cases.json";
import changesCases from "@/test/organization/evaluation-changes-cases.json";
import noEndCases from "@/test/organization/evaluation-no-end-cases.json";
import evaluationCases from "@/test/organization/evaluation-cases.json";
import evaluation from "@/test/organization/evaluation.json";
import completedEvaluation from "@/test/organization/evaluation-job-completed.json";
import failedEvaluation from "@/test/organization/evaluation-job-failed.json";
import pendingEvaluation from "@/test/organization/evaluation-job-pending.json";
import inUse from "@/test/organization/sla-rule-in-use.json";
import notValid from "@/test/organization/sla-rule-not-valid.json";
import withResult from "@/test/organization/sla-rule-with-a-result.json";
import rule from "@/test/organization/sla-rule.json";
import rules from "@/test/organization/sla-rules.json";

import { DeleteRule } from "./DeleteRule";
import { ImportRule } from "./ImportRule";
import { OrganizationProgress } from "./OrganizationProgress";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
  notFound: () => {
    throw new Error("not found");
  },
}));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn(), getPresentation: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });
const DEMO = "This demo shows prepared results only";
// The platform's own shapes, constructed as in the other modules' tests.
const demo = new ApiProblem(403, "Read-only demo", undefined, "urn:pulse:problem:demo-read-only", "r");
const problem = (body: { status: number; title: string; detail: string; type: string; request_id: string }) =>
  new ApiProblem(body.status, body.title, body.detail, body.type, body.request_id);
const id = Promise.resolve({ id: evaluation.id });

async function show(page: Promise<React.ReactNode>) {
  render(await page);
  await act(async () => {});
}

function answer(cases: unknown = evaluationCases, theRule: unknown = rule) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.startsWith("/api/v1/datasets/")) return ok({ name: "Incidents", version: 1 });
    if (path.startsWith("/api/v1/sla-rules/")) return ok(theRule);
    return ok(evaluation);
  }) as typeof apiGet);
  // A narrowed request is answered with unchanged rows of the recorded list, selected here: no
  // narrowed answer is recorded.
  vi.mocked(callApi).mockImplementation((async (path: string) => {
    const asked = new URL(path, "http://pulse").searchParams;
    const [verdict, detail] = [asked.get("verdict"), asked.get("detail")];
    if (!verdict && !detail) return cases;
    const list = cases as typeof evaluationCases;
    const items = list.items.filter(
      (row) => (!verdict || row.verdict === verdict) && (!detail || row.detail === detail),
    );
    return { items, next_cursor: null };
  }) as typeof callApi);
}

describe("an evaluation", () => {
  it("shows the rule, the verdicts, the compliance and the two sentences on what it says", async () => {
    answer();
    await show(EvaluationPage({ params: id }));
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
      "Incidents v1 evaluated against P1 resolved within 4 hours",
    );
    expect(screen.getByText("The limit is 4 h (14,400 seconds), counted around the clock.")).toBeTruthy();
    expect(screen.getByText(WHAT_A_VERDICT_SAYS)).toBeTruthy();
    expect(screen.getByText(HOW_TIME_IS_COUNTED)).toBeTruthy();
    expect(document.body.textContent).toContain("3 of 6 decided cases are met.");
    expect(document.body.textContent).toContain(
      "No case is open or undetermined for an order, so this is also the share of all cases the rule applies to.",
    );
  });

  it("keeps each sentence with links one element inside its paragraph", async () => {
    answer();
    await show(EvaluationPage({ params: id }));
    for (const name of ["Verdicts", "Compliance"]) {
      const links = within(screen.getByRole("region", { name })).getAllByRole("link");
      for (const paragraph of new Set(links.map((link) => link.closest("p")!))) {
        expect(paragraph.childNodes).toHaveLength(1);
        expect(paragraph.firstElementChild?.tagName).toBe("SPAN");
      }
    }
  });

  it("links each verdict with its detail and number, and the two undetermined apart", async () => {
    answer();
    await show(EvaluationPage({ params: id }));
    const section = within(screen.getByRole("region", { name: "Cases by verdict" }));
    const href = (name: string) => section.getByRole("link", { name }).getAttribute("href");
    expect(href("Met: 3")).toBe(`/sla/${evaluation.id}/cases?verdict=met`);
    expect(href("Breached: 3")).toBe(`/sla/${evaluation.id}/cases?verdict=breached&detail=end_recorded`);
    expect(href("Undetermined, order not recorded: 0")).toContain("detail=order");
    expect(href("Undetermined, start not unique: 0")).toContain("detail=attribute");
    expect(href("Does not apply: 93")).toContain("detail=other_value");
    expect(href("Does not apply, value not recorded: 1")).toContain("detail=attribute_not_recorded");
  });

  const asked = () => vi.mocked(callApi).mock.calls.at(-1)![0];
  const casesPage = (query: Record<string, string>) =>
    show(EvaluationCasesPage({ params: id, searchParams: Promise.resolve(query) }));

  it("writes a case's records and elapsed time, each opening its events", async () => {
    answer();
    await casesPage({ verdict: "met" });
    expect(asked()).toContain("/cases?verdict=met");
    expect(screen.getByText("Cases with the verdict: Met")).toBeTruthy();
    expect(screen.getByText("The first Resolve after the first Register incident is recorded within the limit.")).toBeTruthy();
    const row = screen.getByRole("row", { name: /INC-000035/ });
    expect(row.textContent).toContain("record 201, 2026-01-06 06:13:59");
    expect(row.textContent).toContain("2 h 36 min of 4 h");
    expect(within(row).getAllByRole("link")[0]!.getAttribute("href")).toContain("case=INC-000035");
    expect(screen.queryByRole("row", { name: /INC-000028/ })).toBeNull();
  });

  it("lists under a breach with an end the case that is one", async () => {
    answer();
    await casesPage({ verdict: "breached", detail: "end_recorded" });
    expect(asked()).toContain("/cases?verdict=breached&detail=end_recorded");
    expect(screen.getByRole("row", { name: /INC-000028/ }).textContent).toContain("5 h 16 min of 4 h");
  });

  it("says in the cell of a changed value the three sentences", async () => {
    answer(changesCases);
    await casesPage({});
    const cell = within(screen.getByRole("row", { name: /G1/ })).getAllByRole("cell")[0]!;
    expect(cell.textContent).toBe(
      "MetThe value changes after the start. The rule reads the value at the start. " +
        "A value that is a list or an object is not compared and is counted as a change.",
    );
  });

  it.each([
    [noEndCases, "none recorded; last record 3"],
    [applicabilityCases, "Undetermined, start not unique"],
    [atStartCases, "so the limit is met in whichever order they happened."],
    [changesCases, "The value changes after the start. The rule reads the value at the start."],
  ])("says what a case's cells carry (%#)", async (cases, said) => {
    answer(cases);
    await show(EvaluationCasesPage({ params: id, searchParams: Promise.resolve({}) }));
    expect(document.body.textContent).toContain(said);
  });

  it("says an unreadable address, loads no list, and keeps the two states apart", async () => {
    answer();
    await show(EvaluationCasesPage({ params: id, searchParams: Promise.resolve({ verdict: "late" }) }));
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct verdict");
    expect(callApi).not.toHaveBeenCalled();
    cleanup();
    vi.mocked(apiGet).mockResolvedValue({ kind: "unreachable" });
    await show(EvaluationPage({ params: id }));
    expect(screen.getByText("The evaluation cannot be shown while the API is unavailable")).toBeTruthy();
    vi.mocked(apiGet).mockResolvedValue({ kind: "not_found" });
    await expect(EvaluationPage({ params: id })).rejects.toThrow("not found");
  });
});

describe("the SLA rules", () => {
  it("lists the rules with their conditions and limit, and offers the import", async () => {
    vi.mocked(callApi).mockResolvedValue(rules);
    render(<RulesPage />);
    await act(async () => {});
    expect(screen.getByRole("link", { name: "P1 resolved within 4 hours" })).toBeTruthy();
    expect(screen.getByText("1 h 30 min (5,400 seconds)")).toBeTruthy();
    expect(screen.getByText(RULE_HELP)).toBeTruthy();
  });

  it("shows a refusal at the form, and opens the stored rule", async () => {
    const fetch = vi.fn().mockResolvedValueOnce({ ok: false, json: async () => notValid });
    vi.stubGlobal("fetch", fetch);
    render(<ImportRule />);
    await userEvent.click(screen.getByRole("button", { name: "Import rule" }));
    expect(screen.getByRole("alert").textContent).toBe("The condition at /applies_to/0 has 51 values; the limit is 50.");
    fetch.mockResolvedValueOnce({ ok: true, json: async () => rule });
    await userEvent.click(screen.getByRole("button", { name: "Import rule" }));
    expect(push).toHaveBeenCalledWith(`/sla-rules/${rule.id}`);
  });

  it("says one rule in words, its checksum and uses", async () => {
    vi.mocked(apiGet).mockResolvedValue(ok(rule));
    await show(RulePage({ params: id }));
    expect(screen.getByText("Applies to cases whose first Register incident records priority as P1.")).toBeTruthy();
    expect(screen.getByText(`checksum ${rule.checksum}`)).toBeTruthy();
    expect(screen.getByText("0 evaluations use it")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Delete rule" })).toBeTruthy();
  });

  it("offers no deletion of a rule in use and says why", () => {
    render(<DeleteRule rule={withResult as SlaRule} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByText(/This rule has 1 evaluation\./)).toBeTruthy();
  });

  it.each([
    ["in use", problem(inUse), inUse.title],
    ["demo", demo, DEMO],
  ])("says why a deletion was refused (%s)", async (_, refusal, said) => {
    vi.mocked(callApi).mockRejectedValue(refusal);
    render(<DeleteRule rule={rule as SlaRule} />);
    await userEvent.click(screen.getByRole("button", { name: "Delete rule" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    expect(screen.getByRole("alert").textContent).toContain(said);
  });
});

describe("requesting an analysis or an evaluation", () => {
  const press = (name: string) => userEvent.click(screen.getByRole("button", { name }));

  it("opens the job, or the stored result", async () => {
    vi.mocked(callApi).mockResolvedValueOnce(pendingAnalysis).mockResolvedValueOnce(completedAnalysis);
    render(<RequestOrganization datasetId="d" />);
    await press("Analyse resources");
    expect(push).toHaveBeenLastCalledWith(`/organization-jobs/${pendingAnalysis.id}`);
    cleanup();
    render(<RequestOrganization datasetId="d" />);
    await press("Analyse resources");
    expect(push).toHaveBeenLastCalledWith(`/organization/${completedAnalysis.outcome_id}`);
  });

  it.each([
    ["the limit", problem(tooLarge), tooLarge.detail],
    ["demo", demo, DEMO],
  ])("says a refusal beside the button (%s)", async (_, refusal, said) => {
    vi.mocked(callApi).mockRejectedValue(refusal);
    render(<RequestOrganization datasetId="d" />);
    await press("Analyse resources");
    expect(screen.getByRole("alert").textContent).toContain(said);
  });

  it("says the demo refusal beside the button of an evaluation", async () => {
    vi.mocked(callApi).mockRejectedValue(demo);
    render(<RequestSla datasetId="d" rules={rules} />);
    await press("Evaluate this rule");
    expect(screen.getByRole("alert").textContent).toBe(DEMO);
  });

  it("sends the chosen rule and opens its job or result", async () => {
    vi.mocked(callApi).mockResolvedValueOnce(pendingEvaluation).mockResolvedValueOnce(completedEvaluation);
    render(<RequestSla datasetId="d" rules={rules} />);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "SLA rule" }), "P1 resolved within 4 hours");
    await press("Evaluate this rule");
    expect(vi.mocked(callApi).mock.calls[0]![1]!.body).toBe(JSON.stringify({ rule_id: rule.id }));
    expect(push).toHaveBeenLastCalledWith(`/organization-jobs/${pendingEvaluation.id}`);
    cleanup();
    render(<RequestSla datasetId="d" rules={rules} />);
    await press("Evaluate this rule");
    expect(push).toHaveBeenLastCalledWith(`/sla/${completedEvaluation.outcome_id}`);
  });

  it("says when the rules cannot be listed", () => {
    render(<RequestSla datasetId="d" rules={null} />);
    expect(screen.getByText("SLA rules cannot be listed while the API is unavailable")).toBeTruthy();
  });
});

describe("a job", () => {
  const job = (value: unknown) => value as OrganizationJob;

  it("waits, then offers the result of its kind", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockResolvedValue(completedEvaluation);
    render(<OrganizationProgress initial={job(pendingEvaluation)} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("SLA evaluation");
    expect(screen.getByText("Waiting for a worker")).toBeTruthy();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/sla/${completedEvaluation.outcome_id}`,
    );
    cleanup();
    render(<OrganizationProgress initial={job(completedAnalysis)} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Resource analysis");
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/organization/${completedAnalysis.outcome_id}`,
    );
  });

  it("says why it failed, with the limit, and that a deleted rule is gone", () => {
    render(<OrganizationProgress initial={job(failedAnalysis)} />);
    expect(screen.getByRole("alert").textContent).toContain("the log has more resources than the limit of 1");
    cleanup();
    render(<OrganizationProgress initial={job(failedEvaluation)} />);
    expect(screen.getByRole("alert").textContent).toContain("The rule of this evaluation no longer exists");
    expect(screen.queryByRole("link", { name: "The rule of this evaluation" })).toBeNull();
  });

  it("says that contact with the API is lost while it asks again", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockRejectedValue(new ApiProblem(503, "Unavailable", undefined, "about:blank", "r"));
    render(<OrganizationProgress initial={job(pendingAnalysis)} />);
    expect(screen.queryByText("Lost contact with the API; retrying")).toBeNull();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByText("Lost contact with the API; retrying")).toBeTruthy();
    expect(screen.getByText("Waiting for a worker")).toBeTruthy();
  });

  it("says that the job went with its dataset", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockRejectedValue(new ApiProblem(404, "Not found", undefined, "about:blank", "r"));
    render(<OrganizationProgress initial={job(pendingAnalysis)} />);
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("alert").textContent).toBe("This job no longer exists: its dataset was deleted");
  });

  it("is said to be unreachable or missing by its page", async () => {
    vi.mocked(apiGet).mockResolvedValue({ kind: "unreachable" });
    await show(OrganizationJobPage({ params: id }));
    expect(screen.getByText("The job cannot be shown while the API is unavailable")).toBeTruthy();
    vi.mocked(apiGet).mockResolvedValue({ kind: "not_found" });
    await expect(OrganizationJobPage({ params: id })).rejects.toThrow("not found");
  });
});
