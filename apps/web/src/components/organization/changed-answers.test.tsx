/**
 * The states that no recorded answer shows, and nothing else. Each test here stands on a recorded
 * answer with some members changed by `unrecorded`. None of them is evidence for AC-15, AC-20 or
 * for a number of a log: those rest on unchanged recorded answers, in the other test files.
 */
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import DatasetPage from "@/app/datasets/[id]/page";
import { RequestSla } from "@/app/datasets/[id]/RequestSla";
import AnalysisCasesPage from "@/app/organization/[id]/cases/page";
import HandoversPage from "@/app/organization/[id]/handovers/page";
import AnalysisPage from "@/app/organization/[id]/page";
import RulesPage from "@/app/sla-rules/page";
import EvaluationPage from "@/app/sla/[id]/page";
import {
  apiGet,
  getPresentation,
  type Handover,
  type OrganizationCasePage,
  type OrganizationJob,
  type OrganizationResult,
  type OrganizationResultPage,
  type SlaCase,
  type SlaCasePage,
  type SlaResult,
  type SlaResultPage,
  type SlaResultSummary,
  type SlaRule,
  type SlaRulePage,
} from "@/lib/api";
import { callApi } from "@/lib/client";
import {
  complianceParts,
  countedParts,
  evaluationLine,
  refusalSentence,
  returnsParts,
  ruleInUse,
  ruleSentences,
  textOf,
} from "@/lib/organization";
import analyses from "@/test/organization/analyses-of-dataset.json";
import analysis from "@/test/organization/analysis.json";
import failedAnalysis from "@/test/organization/analysis-job-failed.json";
import pendingAnalysis from "@/test/organization/analysis-job-pending.json";
import cases from "@/test/organization/cases.json";
import evaluationCases from "@/test/organization/evaluation-cases.json";
import pendingEvaluation from "@/test/organization/evaluation-job-pending.json";
import evaluation from "@/test/organization/evaluation.json";
import evaluations from "@/test/organization/evaluations-of-dataset.json";
import handovers from "@/test/organization/handovers-between.json";
import pairs from "@/test/organization/pairs.json";
import resources from "@/test/organization/resources.json";
import notValid from "@/test/organization/sla-rule-not-valid.json";
import inUse from "@/test/organization/sla-rule-with-a-result.json";
import rule from "@/test/organization/sla-rule.json";
import rules from "@/test/organization/sla-rules.json";

import { ImportRule } from "./ImportRule";
import { OrganizationProgress } from "./OrganizationProgress";
import { OrganizationSection } from "./OrganizationSection";
import { SlaCasesTable } from "./SlaCasesTable";
import { SlaSection } from "./SlaSection";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn(), getPresentation: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

/**
 * A recorded answer with the members of one state changed. No recorded answer shows that state;
 * the comment at each use names it.
 */
function unrecorded<T extends object>(recorded: T, members: Partial<T>): T {
  return { ...recorded, ...members };
}

const recordedAnalysis = analysis as OrganizationResult;
const recordedResult = evaluation as SlaResult;
const recordedRule = rule as SlaRule;
const ok = (data: unknown) => ({ kind: "ok" as const, data });

async function show(page: Promise<React.ReactNode>) {
  render(await page);
  await act(async () => {});
}

function answer(result: OrganizationResult, handoverList: unknown = handovers) {
  vi.mocked(getPresentation).mockResolvedValue({ resource_names: "recorded" });
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.startsWith("/api/v1/datasets/")) return ok({ name: "Incidents", version: 1 });
    if (path.includes("/resources?")) return ok(resources);
    return ok(result);
  }) as typeof apiGet);
  vi.mocked(callApi).mockImplementation((async (path: string) => {
    if (path.includes("/resources")) return resources;
    if (path.includes("/pairs")) return pairs;
    return handoverList;
  }) as typeof callApi);
}

const analysisPage = () =>
  AnalysisPage({ params: Promise.resolve({ id: recordedAnalysis.id }), searchParams: Promise.resolve({}) });

describe("states of an analysis that no recorded answer shows", () => {
  it("no completed activity names a resource", async () => {
    // State: a dataset without any resource. No recorded answer shows it.
    answer(unrecorded(recordedAnalysis, { resources: 0 }));
    await show(analysisPage());
    expect(
      screen.getByText("No completed activity of this dataset names a resource, so there is nothing to count between resources"),
    ).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("a result of an earlier version of the code", async () => {
    // State: the stored result is not of the current version. No recorded answer shows it.
    answer(unrecorded(recordedAnalysis, { current: false }));
    await show(analysisPage());
    expect(document.body.textContent).toContain("from an earlier version of this code");
  });

  it("more than 12 resources: no matrix, and why", async () => {
    // State: a result of 13 resources. No recorded answer shows it.
    answer(unrecorded(recordedAnalysis, { resources: 13 }));
    await show(analysisPage());
    expect(
      screen.getByText("The matrix is shown for at most 12 resources. This result has 13; the list below is complete."),
    ).toBeTruthy();
    expect(screen.queryByRole("table", { name: /Handovers from the resource/ })).toBeNull();
  });

  it("a narrowing without a handover", async () => {
    // State: an empty page of handovers. No recorded answer shows it.
    answer(recordedAnalysis, unrecorded<{ items: Handover[]; next_cursor: string | null }>(handovers, { items: [], next_cursor: null }));
    await show(
      HandoversPage({
        params: Promise.resolve({ id: recordedAnalysis.id }),
        searchParams: Promise.resolve({ from: "1", to: "2" }),
      }),
    );
    expect(screen.getByText("No handovers")).toBeTruthy();
  });

  it("events that are not completed activities", () => {
    // State: a log with other lifecycle values. No recorded answer of an analysis shows it.
    const result = unrecorded(recordedAnalysis, {
      events: 736,
      steps: 636,
      attributed_steps: 506,
      cases_with_other_events: 100,
      cases_with_unattributed_step: 100,
      other_events: [{ lifecycle: "start", events: 100 }],
    });
    expect(textOf(countedParts("r", result))).toContain(
      "Of 736 events, 636 are completed activities. 100 are not (start: 100), in 100 cases; they and their " +
        "resources take no part. Of the 636, 506 name a resource and 130 do not, in 100 cases.",
    );
  });

  it("cases whose steps name no resource", () => {
    // State: two cases without any resource. No recorded answer shows it.
    const result = unrecorded(recordedAnalysis, { returns: { ...recordedAnalysis.returns, none: 97, no_resource: 2 } });
    expect(textOf(returnsParts("r", result))).toContain(
      "2 more cases have completed activities and none names a resource.",
    );
  });
});

describe("states of an evaluation that no recorded answer shows", () => {
  it("no decided case", () => {
    // State: an evaluation without a decided case. No recorded answer shows it.
    const result = unrecorded(recordedResult, { compliance: { ...recordedResult.compliance, decided: 0 } });
    expect(complianceParts("s", result).map(textOf)).toEqual([
      "No case could be decided, so there is no compliance figure.",
    ]);
  });

  it("a case breached by 20 seconds", async () => {
    // State: a case breached by 20 seconds, its end 4 h 20 s after its start. No recorded answer
    // shows it.
    const recorded = (evaluationCases as SlaCasePage).items.find((row) => row.case_id === "INC-000028")!;
    const late = unrecorded<SlaCase>(recorded, { ended_at: "2026-01-06T05:30:23Z", elapsed_us: 14_420_000_000 });
    vi.mocked(callApi).mockResolvedValue(
      unrecorded(evaluationCases as SlaCasePage, { items: [late], next_cursor: null }),
    );
    render(
      <SlaCasesTable
        id={recordedResult.id}
        datasetId={recordedResult.dataset_id}
        query=""
        within={recordedResult.within_seconds}
        activities={{ start: "Register incident", end: "Resolve" }}
      />,
    );
    await act(async () => {});
    const row = screen.getByRole("row", { name: /INC-000028/ });
    expect(within(row).getByRole("cell", { name: "Breached" })).toBeTruthy();
    expect(within(row).getByRole("cell", { name: "4 h 20 s of 4 h" })).toBeTruthy();
  });

  it("unrecorded applicability in the line of the dataset page", () => {
    // State: a line with cases of unknown applicability. No recorded list of evaluations shows it.
    const summary = unrecorded(evaluations.items[0] as SlaResultSummary, { undetermined_attribute: 2 });
    expect(evaluationLine(summary)).toBe(
      "3 met, 3 breached (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule " +
        "applies to; for 2 more it is not recorded whether the rule applies",
    );
  });
});

describe("states of a rule that no recorded answer shows", () => {
  it("a rule without a condition, and one with two", () => {
    // State: a rule that applies to every case. No recorded answer shows it.
    const every = unrecorded(recordedRule, { rule: { ...recordedRule.rule, applies_to: [] } });
    expect(ruleSentences(every)[0]).toBe("Applies to every case.");
    // State: a rule with two conditions, one of two values. No recorded answer shows it.
    const two = unrecorded(recordedRule, {
      rule: {
        ...recordedRule.rule,
        applies_to: [
          { attribute: "priority", values: ["P3", "P4"] },
          { attribute: "category", values: ["network"] },
        ],
      },
    });
    expect(ruleSentences(two)[0]).toBe(
      "Applies to cases whose first Register incident records priority as one of P3, P4 and category as network.",
    );
  });

  it("a rule that only a live job holds", () => {
    // State: no evaluation yet, one job waiting or running. No recorded answer of a rule shows it.
    expect(ruleInUse(unrecorded(inUse as SlaRule, { results: 0, live_jobs: 1 }))).toEqual([
      "An evaluation with this rule is waiting or running, so the rule cannot be deleted yet.",
    ]);
  });

  it("the other refusals of a document", () => {
    type Refusal = Parameters<typeof refusalSentence>[0];
    // State: each refusal but too_many_values. No recorded answer shows them.
    const of = (name: string, more: Refusal = {}) =>
      refusalSentence(unrecorded<Refusal>(notValid, { rule: name, limit: 4, count: 5, position: "/p", ...more }));
    expect(of("not_json")).toBe("This is not a JSON document.");
    expect(of("duplicate_member")).toBe("An object at /p has the same member twice.");
    expect(of("wrong_shape", { position: "" })).toBe("The value at the top of the document is not what the format has there.");
    expect(of("unsupported_format")).toBe("This is not a Pulse SLA rule of format version 1.");
    expect(of("invalid_name")).toBe(
      "A name at /p is empty, too long (limit 4 characters), begins or ends with a space, or holds a character that cannot be stored.",
    );
    expect(of("too_many_conditions")).toBe("The rule has 5 conditions; the limit is 4.");
    expect(of("duplicate_condition")).toBe("The rule at /p names the same attribute, or the same value, twice.");
    expect(of("invalid_limit")).toBe("The limit must be a whole number of seconds from 1 to 4.");
    expect(of("same_activity")).toBe("The clock cannot start and stop at the same activity.");
    // State: a document over the size limit. No recorded answer shows it.
    const large = of("", { type: "urn:pulse:problem:body-too-large", detail: "The limit is 16384 bytes." });
    expect(large).toBe("The document is too large to import. The limit is 16384 bytes.");
  });
});

describe("states of a job, an evaluation and an import that no recorded answer shows", () => {
  it.each([
    ["an analysis", pendingAnalysis, "Analysing"],
    ["an evaluation", pendingEvaluation, "Evaluating"],
  ])("a job that is running (%s)", (_, pending, said) => {
    // State: a job that a worker holds. No recorded answer shows it.
    render(<OrganizationProgress initial={unrecorded(pending as OrganizationJob, { status: "running" })} />);
    expect(screen.getByText(said)).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Open the result" })).toBeNull();
  });

  it("a job that failed on too many pairs of resources", () => {
    // State: the second limit of an analysis. No recorded answer shows it.
    const job = unrecorded(failedAnalysis as OrganizationJob, {
      error: {
        code: "too_many_resource_pairs",
        detail: "the log has more pairs of resources, or more of them summed over its cases, than the limit of 1",
      },
    });
    render(<OrganizationProgress initial={job} />);
    expect(screen.getByRole("alert").textContent).toContain(
      "the log has more pairs of resources, or more of them summed over its cases, than the limit of 1",
    );
    expect(screen.getByRole("alert").textContent).toContain("Code too_many_resource_pairs");
  });

  it("an evaluation of an earlier version of the code", async () => {
    // State: the stored evaluation is not of the current version. No recorded answer shows it.
    const result = unrecorded(recordedResult, { current: false });
    vi.mocked(apiGet).mockImplementation((async (path: string) => {
      if (path.startsWith("/api/v1/datasets/")) return ok({ name: "Incidents", version: 1 });
      return ok(path.startsWith("/api/v1/sla-rules/") ? rule : result);
    }) as typeof apiGet);
    await show(EvaluationPage({ params: Promise.resolve({ id: result.id }) }));
    expect(document.body.textContent).toContain("from an earlier version of this code");
  });

  it("the demo refuses the import of a rule", async () => {
    // State: the read-only demo answers an import. No recorded answer shows it.
    type Refusal = Parameters<typeof refusalSentence>[0];
    const refusal = unrecorded<Refusal>(notValid, { type: "urn:pulse:problem:demo-read-only" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, json: async () => refusal }));
    render(<ImportRule />);
    await userEvent.click(screen.getByRole("button", { name: "Import rule" }));
    expect(screen.getByRole("alert").textContent).toBe("This demo shows prepared results only");
  });
});

describe("lists of more than one page, which no recorded answer shows", () => {
  const all = (rules as SlaRulePage).items;
  // The rows of the recorded list, unchanged, in two pages.
  const first = unrecorded(rules as SlaRulePage, { items: all.slice(0, 1), next_cursor: "next" });
  const second = unrecorded(rules as SlaRulePage, { items: all.slice(1) });

  it("the newest 100 of a dataset are listed", () => {
    // State: more than 100 analyses and evaluations of one dataset.
    render(
      <>
        <OrganizationSection results={unrecorded(analyses as OrganizationResultPage, { next_cursor: "next" })}>
          {null}
        </OrganizationSection>
        <SlaSection results={unrecorded(evaluations as SlaResultPage, { next_cursor: "next" })}>{null}</SlaSection>
      </>,
    );
    expect(screen.getAllByText("The newest 100 are listed")).toHaveLength(2);
  });

  it("loads more rules beside the request of an evaluation", async () => {
    // State: more rules than one page holds.
    vi.mocked(callApi).mockResolvedValue(second);
    render(<RequestSla datasetId="d" rules={first} />);
    expect(screen.getAllByRole("option")).toHaveLength(1);
    await userEvent.click(screen.getByRole("button", { name: "Load more rules" }));
    expect(screen.getAllByRole("option")).toHaveLength(all.length);
    expect(screen.queryByRole("button", { name: "Load more rules" })).toBeNull();
    expect(vi.mocked(callApi).mock.calls[0]![0]).toContain("cursor=next");
  });

  it("appends the second page of a list", async () => {
    // State: a list with a second page.
    vi.mocked(callApi).mockResolvedValueOnce(first).mockResolvedValueOnce(second);
    render(<RulesPage />);
    await act(async () => {});
    expect(screen.getAllByRole("row")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Load 50 more" }));
    expect(screen.getAllByRole("row")).toHaveLength(all.length + 1);
    expect(screen.getByText(`${all.length} shown · end of list`)).toBeTruthy();
    expect(vi.mocked(callApi).mock.calls[1]![0]).toContain("cursor=next");
  });
});

describe("empty lists, which no recorded answer shows", () => {
  const noRules = unrecorded(rules as SlaRulePage, { items: [], next_cursor: null });

  it("a narrowing of the cases without a case", async () => {
    // State: an empty page of cases.
    answer(recordedAnalysis, unrecorded(cases as OrganizationCasePage, { items: [], next_cursor: null }));
    await show(
      AnalysisCasesPage({
        params: Promise.resolve({ id: recordedAnalysis.id }),
        searchParams: Promise.resolve({ returns: "returns" }),
      }),
    );
    expect(screen.getByText("No cases")).toBeTruthy();
  });

  it("no SLA rule", async () => {
    // State: no rule is imported.
    vi.mocked(callApi).mockResolvedValue(noRules);
    render(<RulesPage />);
    await act(async () => {});
    expect(screen.getByText("No SLA rules")).toBeTruthy();
    cleanup();
    render(<RequestSla datasetId="d" rules={noRules} />);
    expect(screen.getByRole("link", { name: "Import an SLA rule first" }).getAttribute("href")).toBe("/sla-rules");
  });

  it("a dataset without an analysis or an evaluation", async () => {
    // State: nothing is stored for the dataset.
    const none = { items: [], next_cursor: null };
    vi.mocked(getPresentation).mockResolvedValue({ resource_names: "recorded" });
    vi.mocked(apiGet).mockImplementation((async (path: string) => {
      if (path.includes("/organization?")) return ok(unrecorded(analyses as OrganizationResultPage, none));
      if (path.includes("/sla?")) return ok(unrecorded(evaluations as SlaResultPage, none));
      if (path.includes("/sla-rules?")) return ok(noRules);
      if (path.includes("/variants")) return ok(none);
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
    vi.mocked(callApi).mockResolvedValue(none);
    await show(DatasetPage({ params: Promise.resolve({ id: "d" }), searchParams: Promise.resolve({}) }));
    const region = (name: string) => within(screen.getByRole("region", { name }));
    expect(region("Resources and handovers").getByText("No analysis yet")).toBeTruthy();
    expect(region("Service levels").getByText("No evaluation yet")).toBeTruthy();
  });
});
