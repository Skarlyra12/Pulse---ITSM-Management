/**
 * The sentences of the interface specification, section 3, over the recorded answers. Where a
 * state has no recorded answer (a refusal rule, a result without a decided case), the pure
 * function is given an argument of its own here; no component test does that.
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
  evaluationLine,
  HANDOVER_SENTENCE,
  LEAST_NUMBERS,
  matrixRefusal,
  neighbouringParts,
  readCasesNarrow,
  readHandoversNarrow,
  readSlaNarrow,
  refusalSentence,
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

  it("states events that are not completed activities with each lifecycle value", () => {
    const other = { ...analysis, events: 736, steps: 636, attributed_steps: 506, cases_with_other_events: 100 };
    other.other_events = [{ lifecycle: "start", events: 100 }];
    other.cases_with_unattributed_step = 100;
    expect(textOf(countedParts("r", other))).toContain(
      "Of 736 events, 636 are completed activities. 100 are not (start: 100), in 100 cases; they and their " +
        "resources take no part. Of the 636, 506 name a resource and 130 do not, in 100 cases.",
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

describe("returns, and the words on workload and handovers", () => {
  it("adds the three classes up and names the fourth only when it has cases", () => {
    expect(textOf(returnsParts("r", analysis))).toBe(
      "Of the 100 cases with a step that names a resource, 1 returns to a resource, 0 may return (the order of " +
        "their steps is not recorded) and 99 do not.",
    );
    const nameless = { ...analysis, returns: { ...analysis.returns, none: 97, no_resource: 2 } };
    expect(textOf(returnsParts("r", nameless))).toContain(
      "2 more cases have completed activities and none names a resource.",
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

  it("says the four counts of an evaluation and the unrecorded applicability", () => {
    const summary = evaluations.items[0] as SlaResultSummary;
    const line =
      "3 met, 3 breached (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule applies to";
    expect(evaluationLine(summary)).toBe(line);
    expect(evaluationLine({ ...summary, undetermined_attribute: 2 })).toBe(
      `${line}; for 2 more it is not recorded whether the rule applies`,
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

  it("has no figure when no case is decided", () => {
    const none = { ...result, compliance: { ...result.compliance, decided: 0 } };
    expect(complianceParts("s", none).map(textOf)).toEqual([
      "No case could be decided, so there is no compliance figure.",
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
    const open = { ...rule, rule: { ...rule.rule, applies_to: [] } } as SlaRule;
    expect(ruleSentences(open)[0]).toBe("Applies to every case.");
    const two = {
      ...rule,
      rule: { ...rule.rule, applies_to: [{ attribute: "priority", values: ["P3", "P4"] }, { attribute: "category", values: ["network"] }] },
    } as SlaRule;
    expect(ruleSentences(two)[0]).toBe(
      "Applies to cases whose first Register incident records priority as one of P3, P4 and category as network.",
    );
  });

  it("says why a rule cannot be deleted", () => {
    expect(ruleUses(1)).toBe("1 evaluation uses it");
    expect(ruleUses(0)).toBe("0 evaluations use it");
    expect(ruleInUse(inUse as SlaRule)).toEqual([
      "This rule has 1 evaluation. An evaluation leaves only with its dataset, so the rule cannot be deleted before them.",
    ]);
    expect(ruleInUse({ results: 0, live_jobs: 1 })).toEqual([
      "An evaluation with this rule is waiting or running, so the rule cannot be deleted yet.",
    ]);
  });

  it("says one sentence for each refusal, with the limit, count and position and no value", () => {
    expect(refusalSentence(notValid)).toBe("The condition at /applies_to/0 has 51 values; the limit is 50.");
    const of = (rule: string, more: object = {}) =>
      refusalSentence({ type: notValid.type, rule, limit: 4, count: 5, position: "/p", ...more });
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
    expect(
      refusalSentence({ type: "urn:pulse:problem:body-too-large", detail: "The limit is 16384 bytes." }),
    ).toBe("The document is too large to import. The limit is 16384 bytes.");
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
