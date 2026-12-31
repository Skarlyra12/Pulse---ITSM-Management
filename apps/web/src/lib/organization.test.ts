/**
 * The sentences of the interface specification, section 3, over unchanged recorded answers. The
 * states that no recorded answer shows are in components/organization/changed-answers.test.tsx.
 */
import { describe, expect, it } from "vitest";

import orderedAnalysis from "@/test/organization/analysis.json";
import unorderedAnalysis from "@/test/organization/analysis-order-not-recorded.json";
import analyses from "@/test/organization/analyses-of-dataset.json";
import unorderedList from "@/test/organization/analyses-of-dataset-order-not-recorded.json";
import applicability from "@/test/organization/evaluation-applicability.json";
import changes from "@/test/organization/evaluation-changes.json";
import noEnd from "@/test/organization/evaluation-no-end.json";
import evaluation from "@/test/organization/evaluation.json";
import evaluations from "@/test/organization/evaluations-of-dataset.json";
import resources from "@/test/organization/resources.json";
import notValid from "@/test/organization/sla-rule-not-valid.json";
import rule from "@/test/organization/sla-rule.json";
import inUse from "@/test/organization/sla-rule-with-a-result.json";
import type { OrganizationResult, OrganizationResultSummary, SlaResult, SlaResultSummary, SlaRule } from "./api";
import {
  analysisLine,
  casesHref,
  changedParts,
  complianceParts,
  countedParts,
  elapsedWords,
  evaluationLine,
  HANDOVER_SENTENCE,
  LEAST_NUMBERS,
  matrixRefusal,
  neighbouringParts,
  otherEventsSentence,
  type Part,
  readCasesNarrow,
  readHandoversNarrow,
  readSlaNarrow,
  refusalSentence,
  resourceFacts,
  RETURN_SENTENCE,
  returnsParts,
  ruleInUse,
  ruleSentences,
  ruleUses,
  stepShare,
  sumSentence,
  textOf,
  verdictParts,
  verdictSentence,
  WORKLOAD_SENTENCE,
} from "./organization";

const analysis = orderedAnalysis as OrganizationResult;
const unordered = unorderedAnalysis as OrganizationResult;
const result = evaluation as SlaResult;
const activities = { start: "Register incident", end: "Resolve" };

/** The addresses of the links, in the order in which a reader meets them. */
const addresses = (parts: Part[]) => parts.flatMap((p) => (typeof p === "string" ? [] : [p.href]));

describe("what was counted, and neighbouring steps", () => {
  it("says the sentences of the specification for the committed ITSM log", () => {
    expect(textOf(countedParts("r", analysis))).toBe(
      "Of 100 cases, 100 have a completed activity and 0 have none. All 571 events are completed activities; " +
        "396 name a resource and 175 do not, in 100 cases.",
    );
    expect(textOf(neighbouringParts("r", analysis))).toBe(
      "Between neighbouring steps of a case there are 471 pairs. 110 are handovers, in 100 cases: the two steps " +
        "name different resources. 171 stay with the same resource, in 79 cases. In 190 a resource is not " +
        "recorded, in 100 cases. In 0 the order of the steps is not recorded.",
    );
  });

  it("goes on with the two bounds when an order is not recorded", () => {
    expect(textOf(neighbouringParts("r", unordered))).toContain(
      "In 3 the order of the steps is not recorded. Steps recorded at the same instant have no recorded order, " +
        "so 3 pairs, in 1 case, cannot be read. The log holds at least 10 and at most 13 handovers. These are " +
        "bounds: the number lies between them and need not reach either.",
    );
  });

  it("links every figure to the cases that hold it", () => {
    const hrefs = neighbouringParts("r", analysis).flatMap((p) => (typeof p === "string" ? [] : [p.href]));
    expect(hrefs).toEqual(
      ["handover", "handover", "same_resource", "same_resource", "resource_not_recorded", "resource_not_recorded", "order_not_recorded"].map(
        (name) => casesHref("r", { pair_class: name }),
      ),
    );
    expect(sumSentence(analysis, "same_resource")).toBe("The 171 pairs are the sum of the last column over these 79 cases.");
    expect(sumSentence(analysis, "unattributed_step")).toBe("The 175 steps are the sum of the last column over these 100 cases.");
  });
});

// The addresses below are written out by hand from the data model, section 4.
describe("the addresses of the sentences of an analysis", () => {
  it("opens what was counted", () => {
    expect(addresses(countedParts("r", analysis))).toEqual([
      "/organization/r/cases",
      "/organization/r/cases?returns=without_steps",
      "/organization/r/cases",
      "/organization/r/cases",
      "/organization/r/cases?unattributed_step=true",
      "/organization/r/cases?unattributed_step=true",
    ]);
  });

  it("opens each class of returns", () => {
    expect(addresses(returnsParts("r", analysis))).toEqual([
      "/organization/r/cases?returns=returns",
      "/organization/r/cases?returns=order_not_recorded",
      "/organization/r/cases?returns=none",
    ]);
  });

  it("opens every figure of one resource", () => {
    expect(resourceFacts("r", analysis, resources.items[0]!).map(addresses)).toEqual([
      ["/organization/r/cases?resource=1", "/organization/r/cases", "/organization/r/cases?resource=1"],
      ["/organization/r/handovers?from=1", "/organization/r/handovers?to=1"],
      ["#pairs"],
      ["/organization/r/cases?returned_to=1"],
      ["/organization/r/cases?may_return_to=1"],
    ]);
  });
});

describe("the addresses of the sentences of an evaluation", () => {
  const verdicts = [
    "/sla/s/cases",
    "/sla/s/cases?verdict=no_start",
    "/sla/s/cases?applies=yes",
    "/sla/s/cases?applies=no",
    "/sla/s/cases?verdict=not_applicable&detail=other_value",
    "/sla/s/cases?verdict=not_applicable&detail=attribute_not_recorded",
  ];
  const outcomes = [
    "/sla/s/cases?verdict=met",
    "/sla/s/cases?verdict=breached",
    "/sla/s/cases?verdict=breached&detail=end_recorded",
    "/sla/s/cases?verdict=breached&detail=end_not_recorded",
    "/sla/s/cases?verdict=open",
    "/sla/s/cases?verdict=undetermined&detail=order",
  ];

  it("opens every figure of the verdicts, the unknown applicability where there is one", () => {
    expect(addresses(verdictParts("s", result, "Register incident"))).toEqual([...verdicts, ...outcomes]);
    expect(addresses(verdictParts("s", applicability as SlaResult, "Register incident"))).toEqual([
      ...verdicts,
      "/sla/s/cases?applies=not_recorded",
      ...outcomes,
    ]);
  });

  it("opens each side of a changed value", () => {
    expect(changedParts("s", changes as SlaResult).map(addresses)).toEqual([
      ["/sla/s/cases?applies=yes&attribute_changed=true", "/sla/s/cases?applies=yes"],
      ["/sla/s/cases?applies=no&attribute_changed=true", "/sla/s/cases?applies=no"],
    ]);
  });

  it("opens the figures of the compliance, the range and the cases that may belong", () => {
    expect(complianceParts("s", noEnd as SlaResult).map(addresses)).toEqual([
      ["/sla/s/cases?verdict=met"],
      ["/sla/s/cases?verdict=open", "/sla/s/cases?verdict=undetermined&detail=order", "/sla/s/cases?applies=yes"],
    ]);
    expect(complianceParts("s", applicability as SlaResult).map(addresses)).toEqual([
      ["/sla/s/cases?verdict=met"],
      [],
      ["/sla/s/cases?applies=not_recorded"],
    ]);
  });
});

describe("the Elapsed cell, beside its limit", () => {
  // The values of datasets/synthetic/sla-fixtures/limit-boundary/expected.json.
  it.each([
    ["B1", 3_600_000_000, 3_600, "1 h of 1 h"],
    ["B2", 3_600_000_001, 3_600, "1 h 1 µs of 1 h"],
    ["B3", 3_600_000_000, 3_600, "1 h of 1 h"],
    ["B4", 3_599_999_999, 3_600, "59 min 59 s 999 ms 999 µs of 1 h"],
    ["20 s over 4 h", 14_420_000_000, 14_400, "4 h 20 s of 4 h"],
    ["20 s under 4 h", 14_380_000_000, 14_400, "3 h 59 min 40 s of 4 h"],
    ["far over 4 h", 18_974_000_000, 14_400, "5 h 16 min of 4 h"],
    ["29 min over 3 d", 260_940_000_000, 259_200, "3 d 29 min of 3 d"],
    ["15 s over a limit with seconds", 5_445_000_000, 5_430, "1 h 30 min 45 s of 1 h 30 min 30 s"],
  ])("%s", (_, elapsed_us, within, said) => {
    expect(elapsedWords({ elapsed_us }, within)).toBe(said);
  });

  it("is empty when no end decided the verdict", () => {
    expect(elapsedWords({ elapsed_us: null }, 3_600)).toBe("");
  });
});

describe("the events of a case that are not completed activities", () => {
  it("is said for one and for more", () => {
    expect(otherEventsSentence(1)).toBe("1 of its events is not a completed activity and takes no part");
    expect(otherEventsSentence(2)).toBe("2 of its events are not completed activities and take no part");
  });
});

describe("returns, and the words on workload and handovers", () => {
  it("adds the three classes up", () => {
    expect(textOf(returnsParts("r", analysis))).toBe(
      "Of the 100 cases with a step that names a resource, 1 returns to a resource, 0 may return (the order of " +
        "their steps is not recorded) and 99 do not.",
    );
  });

  it("keeps the sentences of the specification", () => {
    expect(RETURN_SENTENCE).toBe(
      "A case returns to a resource when it has a step by it, a later step by another resource, and a later " +
        "step by the first again. A return is a recorded sequence of steps. By itself it is neither rework nor " +
        "inefficiency: nothing records that the case left the resource in between, and two resources that work " +
        "on a case at the same time look the same.",
    );
    expect(WORKLOAD_SENTENCE).toBe(
      "These are counts of recorded steps and cases. They are not a measure of productivity, utilisation or " +
        "individual performance, nor of effort, time spent or the quality of work. A resource can be a person, " +
        "a team or a system.",
    );
    expect(HANDOVER_SENTENCE).toBe(
      "A handover is two neighbouring steps of a case that different resources recorded. It shows what the log " +
        "recorded, not that work was passed from one to the other. Steps of work done in parallel alternate in " +
        "the same way.",
    );
    expect(LEAST_NUMBERS).toBe(
      "The order of some steps is not recorded. Each number of handovers here is the least that the log " +
        "supports; it can be higher.",
    );
    expect(stepShare(240, 396)).toBe("240 of 396 (60.6%)");
    expect(matrixRefusal(13)).toBe(
      "The matrix is shown for at most 12 resources. This result has 13; the list below is complete.",
    );
  });
});

describe("the lines of the dataset page", () => {
  it("keeps the uncertainty of the order", () => {
    expect(analysisLine(analyses.items[0] as OrganizationResultSummary)).toBe(
      "5 resources, 110 handovers in 100 cases with a completed activity",
    );
    expect(analysisLine(unorderedList.items[0] as OrganizationResultSummary)).toBe(
      "4 resources, at least 10 handovers in 4 cases with a completed activity; " +
        "the order of 3 neighbouring pairs is not recorded",
    );
  });

  it("says the four counts of an evaluation", () => {
    expect(evaluationLine(evaluations.items[0] as SlaResultSummary)).toBe(
      "3 met, 3 breached (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule applies to",
    );
  });
});

describe("an evaluation", () => {
  it("says the four groups and the verdicts", () => {
    expect(textOf(verdictParts("s", result, "Register incident"))).toBe(
      "Of 100 cases, 100 have a completed Register incident and 0 have none. The rule applies to 6 of them and " +
        "does not apply to 94: 93 record another value, and 1 does not record it. Of the 6: 3 are met. 3 are " +
        "breached: 3 with an end after the limit, 0 without a recorded end. 0 are open. 0 are undetermined " +
        "because an order is not recorded.",
    );
  });

  it("keeps the cases of unknown applicability apart from every other number", () => {
    const unknown = applicability as SlaResult;
    expect(textOf(verdictParts("s", unknown, "Register incident"))).toContain(
      "The rule applies to 1 of them and does not apply to 3: 2 record another value, and 1 does not record it. " +
        "For 2 cases the log does not record whether the rule applies: several starts at the first instant differ. " +
        "Of the 1: 1 is met.",
    );
    expect(complianceParts("s", unknown).map(textOf)).toEqual([
      "1 of 1 decided case is met.",
      "No case is open or undetermined for an order, so this is also the share of all cases the rule applies to.",
      "2 more cases may belong to the rule; they are not counted here.",
    ]);
  });

  it("states the rate and the range as two sentences", () => {
    expect(complianceParts("s", noEnd as SlaResult).map(textOf)).toEqual([
      "0 of 2 decided cases are met.",
      "Counting the 4 open cases and the 0 undetermined for an order either way, between 0 and 4 of the 6 cases " +
        "the rule applies to are met.",
    ]);
  });

  it("says a change of value for each side that has one", () => {
    const said = changedParts("s", changes as SlaResult).map(textOf);
    expect(said).toEqual([
      "In 2 of the 3 cases the value changes after the start. The rule reads the value at the start. " +
        "A value that is a list or an object is not compared and is counted as a change.",
      "In 2 of the 2 cases that the rule does not apply to, the value changes after the start; they stay outside " +
        "the rule for the same reason. A value that is a list or an object is not compared and is counted as a change.",
    ]);
    expect(changedParts("s", result)).toEqual([]);
  });

  it("explains each verdict in the words of the table", () => {
    const said = (verdict: Parameters<typeof verdictSentence>[0], detail: Parameters<typeof verdictSentence>[1], atStart = false) =>
      verdictSentence(verdict, detail, activities, atStart);
    expect(said("met", null)).toBe("The first Resolve after the first Register incident is recorded within the limit.");
    expect(said("met", null, true)).toBe(
      "A Resolve is recorded at the same instant as the first Register incident, and the next one within the " +
        "limit, so the limit is met in whichever order they happened.",
    );
    expect(said("breached", "end_recorded")).toBe(
      "The first Resolve after the first Register incident is recorded later than the limit.",
    );
    expect(said("breached", "end_not_recorded")).toBe(
      "No Resolve is recorded after the first Register incident, and the case has a later record beyond the limit.",
    );
    expect(said("open", null)).toBe(
      "No Resolve is recorded after the first Register incident, and no record of the case lies beyond the limit. " +
        "The log does not say what happened afterwards.",
    );
    expect(said("undetermined", "order")).toBe(
      "A Resolve is recorded at the same instant as the first Register incident. If it came after, the limit is " +
        "met; if it came before, it is not, or not yet. The log does not record which.",
    );
    expect(said("undetermined", "attribute")).toBe(
      "Several Register incident are recorded at the first instant, and they differ on what the rule asks of a " +
        "case. The log does not record whether the rule applies.",
    );
    expect(said("not_applicable", "other_value")).toBe("The first Register incident records another value.");
    expect(said("not_applicable", "attribute_not_recorded")).toBe(
      "The first Register incident does not record what the rule asks for.",
    );
    expect(said("no_start", null)).toBe("The case has no completed Register incident.");
  });
});

describe("rules", () => {
  it("says a rule in three sentences, the limit with its seconds", () => {
    expect(ruleSentences(rule as SlaRule)).toEqual([
      "Applies to cases whose first Register incident records priority as P1.",
      "The clock starts at the first completed Register incident and stops at the first completed Resolve after it.",
      "The limit is 4 h (14,400 seconds), counted around the clock.",
    ]);
  });

  it("says why a rule cannot be deleted", () => {
    expect(ruleUses(1)).toBe("1 evaluation uses it");
    expect(ruleUses(0)).toBe("0 evaluations use it");
    expect(ruleInUse(inUse as SlaRule)).toEqual([
      "This rule has 1 evaluation. An evaluation leaves only with its dataset, so the rule cannot be deleted before them.",
    ]);
  });

  it("says a refusal with the limit, count and position and no value", () => {
    expect(refusalSentence(notValid)).toBe("The condition at /applies_to/0 has 51 values; the limit is 50.");
  });
});

describe("an address", () => {
  it("is read only when a sentence says it", () => {
    expect(readCasesNarrow({}).unreadable).toEqual([]);
    expect(readCasesNarrow({ resource: "1", with: "2" }).unreadable).toEqual([]);
    expect(readCasesNarrow({ with: "2" }).unreadable).toEqual(["second resource"]);
    expect(readCasesNarrow({ resource: "1", returns: "none" }).unreadable).toEqual(["return class", "resource"]);
    expect(readCasesNarrow({ resource: "Service Desk" }).unreadable).toEqual(["resource"]);
    expect(readCasesNarrow({ other_events: "false" }).unreadable).toEqual(["other events"]);
    expect(readHandoversNarrow({}).unreadable).toEqual(["from", "to or case"]);
    expect(readHandoversNarrow({ case: "a", from: "1" }).unreadable).toEqual(["from", "case"]);
    expect(readHandoversNarrow({ from: "1", to: "2" }).unreadable).toEqual([]);
    expect(readSlaNarrow({ verdict: "breached", detail: "end_recorded" }).unreadable).toEqual([]);
    expect(readSlaNarrow({ applies: "no", attribute_changed: "true" }).unreadable).toEqual([]);
    expect(readSlaNarrow({ detail: "order" }).unreadable).toEqual(["detail"]);
    expect(readSlaNarrow({ verdict: "met", detail: "order" }).unreadable).toEqual(["verdict", "detail"]);
    expect(readSlaNarrow({ verdict: "met", applies: "yes" }).unreadable).toEqual(["verdict", "applies"]);
    expect(readSlaNarrow({ attribute_changed: "true" }).unreadable).toEqual(["changed value"]);
  });
});
