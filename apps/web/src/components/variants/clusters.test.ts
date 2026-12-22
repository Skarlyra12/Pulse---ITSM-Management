import { describe, expect, it } from "vitest";

import type { VariantChange, VariantDifference } from "@/lib/api";
import added from "@/test/variants/difference-added.json";
import removedLast from "@/test/variants/difference-removed-last.json";
import removed from "@/test/variants/difference-removed.json";
import replaced from "@/test/variants/difference.json";

import {
  changeSentences,
  guaranteeSentence,
  leftOutSentence,
  readThreshold,
  ruleSentence,
} from "./clusters";

const changes = (difference: unknown) => changeSentences((difference as VariantDifference).changes);

describe("the difference in words", () => {
  // Worked out by hand: from ABCD to ACBD, to ABCDD, to ABD and to ABC.
  it("says what each recorded difference does", () => {
    expect(changes(replaced)).toEqual(["replaces step 2, B, with C", "replaces step 3, C, with B"]);
    expect(changes(added)).toEqual(["adds D after step 4"]);
    expect(changes(removed)).toEqual(["removes step 3, C"]);
    expect(changes(removedLast)).toEqual(["removes step 4, D"]);
  });

  /**
   * A change list written short: "=A" keeps, "-A" removes, "+X" adds, "A>X" replaces. The step
   * numbers count along the two sequences, as the API's do.
   */
  function list(...ops: string[]): VariantChange[] {
    let from = 0;
    let to = 0;
    return ops.map((text) => {
      const [before, after] = text.split(">");
      if (after) {
        return { op: "replace", from_step: ++from, from_activity: before!, to_step: ++to, to_activity: after };
      }
      const activity = text.slice(1);
      if (text[0] === "+") return { op: "add", from_step: null, from_activity: null, to_step: ++to, to_activity: activity };
      if (text[0] === "-") return { op: "remove", from_step: ++from, from_activity: activity, to_step: null, to_activity: null };
      return { op: "keep", from_step: ++from, from_activity: activity, to_step: ++to, to_activity: activity };
    });
  }

  it.each([
    ["an addition first", ["+X", "=A", "=B", "=C"], ["adds X before step 1"]],
    ["an addition in the middle", ["=A", "+X", "=B", "=C"], ["adds X after step 1"]],
    ["an addition last", ["=A", "=B", "=C", "+X"], ["adds X after step 3"]],
    ["a removal first", ["-A", "=B", "=C"], ["removes step 1, A"]],
    ["a removal in the middle", ["=A", "-B", "=C"], ["removes step 2, B"]],
    ["a removal last", ["=A", "=B", "-C"], ["removes step 3, C"]],
    ["a replacement first", ["A>X", "=B", "=C"], ["replaces step 1, A, with X"]],
    ["a replacement in the middle", ["=A", "B>X", "=C"], ["replaces step 2, B, with X"]],
    ["a replacement last", ["=A", "=B", "C>X"], ["replaces step 3, C, with X"]],
    ["adjacent additions before step 1", ["+X", "+Y", "=A"], ["adds X, then Y before step 1"]],
    ["adjacent removals", ["=A", "-B", "-C"], ["removes step 2, B", "removes step 3, C"]],
    ["a replacement then an addition", ["A>X", "+Y", "=B"], ["replaces step 1, A, with X", "adds Y after step 1"]],
    ["an addition then a replacement", ["=A", "+Y", "B>X"], ["adds Y after step 1", "replaces step 2, B, with X"]],
    ["an addition after a removal", ["=A", "-B", "+X", "=C"], ["removes step 2, B", "adds X after step 2"]],
    ["additions apart", ["+X", "=A", "=B", "+Y"], ["adds X before step 1", "adds Y after step 2"]],
    [
      "changes apart",
      ["-A", "=B", "C>X", "=D", "+Y"],
      ["removes step 1, A", "replaces step 3, C, with X", "adds Y after step 4"],
    ],
    ["a repeated activity", ["=A", "-A", "=B", "+A"], ["removes step 2, A", "adds A after step 3"]],
  ])("numbers %s by the first variant's steps", (_name, ops, sentences) => {
    expect(changeSentences(list(...ops))).toEqual(sentences);
  });
});

describe("the sentences of a threshold", () => {
  it.each([
    [1, "1 step", "2 steps", "at most 1 added, removed or replaced step,"],
    [2, "2 steps", "4 steps", "at most 2 added, removed or replaced steps,"],
    [3, "3 steps", "6 steps", "at most 3 added, removed or replaced steps,"],
  ])("states both numbers at %i", (threshold, within, apart, rule) => {
    expect(guaranteeSentence(threshold)).toBe(
      `Every variant is within ${within} of the first one of its group. Two others in a group can be up to ${apart} apart.`,
    );
    expect(ruleSentence(threshold)).toContain(rule);
  });

  it("reads a threshold of an address, or says that it cannot", () => {
    expect(readThreshold({})).toBe(1);
    expect(readThreshold({ max_edits: "3" })).toBe(3);
    for (const bad of ["0", "4", "1.0", "", ["1", "2"]]) expect(readThreshold({ max_edits: bad })).toBeNull();
  });
});

describe("what was left out", () => {
  const limits = { max_steps: 1, min_cases: 2 };
  it("writes one and several", () => {
    expect(leftOutSentence("too_rare", { variants: 1, cases: 1 }, limits)).toBe(
      "with 1 case is left out as rare: fewer than 2 cases",
    );
    expect(leftOutSentence("too_rare", { variants: 2, cases: 2 }, limits)).toBe(
      "with 2 cases are left out as rare: fewer than 2 cases each",
    );
    expect(leftOutSentence("too_long", { variants: 2, cases: 3 }, limits)).toBe(
      "with 3 cases are left out as long: more than 1 step",
    );
    expect(leftOutSentence("alone", { variants: 1, cases: 2 }, limits)).toBe(
      "with 2 cases is left alone, with nothing to be compared with",
    );
  });
});
