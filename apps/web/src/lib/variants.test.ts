import { describe, expect, it } from "vitest";

import {
  caseDifference,
  casesHref,
  classWords,
  comparisonCasesHref,
  describeCases,
  describeFilter,
  filterParams,
  mayReadAsChange,
  NO_FILTER,
  ordinal,
  readClass,
  readFilter,
  shareDifference,
  timeFromField,
  timeToField,
  toCaseFilter,
  toFilterInput,
  variantShare,
} from "./variants";

describe("comparisons", () => {
  it("leaves unset conditions out of a request and reads a stored definition back", () => {
    expect(toFilterInput(NO_FILTER)).toEqual({});
    expect(toFilterInput({ ...NO_FILTER, to: "2026-03-03T00:00:00Z", ends_with: ["Close"] })).toEqual({
      period: { from: null, to: "2026-03-03T00:00:00Z" },
      ends_with: ["Close"],
    });
    expect(toCaseFilter({ period: null, starts_with: null, ends_with: ["Close"], version: 1 })).toEqual({
      ...NO_FILTER,
      ends_with: ["Close"],
    });
  });

  it("describes a definition in words", () => {
    expect(describeCases(NO_FILTER)).toBe("all cases");
    expect(
      describeCases({ from: "2026-03-02T00:00:00Z", to: "2026-03-03T00:00:00Z", starts_with: ["R"], ends_with: ["C", "D"] }),
    ).toBe(
      "cases that started at or after 2026-03-02\u00a0UTC and before 2026-03-03\u00a0UTC, with first step R, with last step C or D",
    );
    // Only an exact midnight loses its time, and a time never leaves its date.
    expect(describeCases({ ...NO_FILTER, from: "2026-03-02T00:00:00.000001Z", to: "2026-03-02T09:00:00Z" })).toBe(
      "cases that started at or after 2026-03-02\u00a000:00:00.000001\u00a0UTC and before 2026-03-02\u00a009:00:00\u00a0UTC",
    );
  });

  it("says new and disappeared only where the comparison reads as a change", () => {
    expect(classWords("only_in_b", false, true)).toBe("new");
    expect(classWords("only_in_a", false, true)).toBe("disappeared");
    expect(classWords("only_in_b", false, false)).toBe("only in B");
    expect(classWords("only_in_a", false, false)).toBe("only in A");
    for (const reads of [true, false]) {
      expect(classWords("undetermined", false, reads)).toBe("undetermined");
      expect(classWords("not_checked", false, reads)).toBe("not checked");
      expect(classWords("common", true, reads)).toBe("in both, if the order is right");
      expect(classWords("common", false, reads)).toBe("in both");
    }
  });

  it("works the difference out from the four counts", () => {
    // 1/5 - 2/3 = -7/15 = -46.67 points.
    expect(shareDifference(2, 3, 1, 5)).toBe("−46.7 pp");
    expect(shareDifference(0, 3, 2, 5)).toBe("+40 pp");
    expect(shareDifference(1, 2, 2, 4)).toBe("0 pp");
    // 1/3000 - 1/3001 is about 0.000011 points.
    expect(shareDifference(1, 3001, 1, 3000)).toBe("+<0.1 pp");
    expect(caseDifference(2, 1)).toBe("−1 case");
    expect(caseDifference(0, 2)).toBe("+2 cases");
    expect(caseDifference(1, 1)).toBe("0 cases");
  });

  it("reads the class of an address, and names what it cannot read", () => {
    expect(readClass({ change: "common", unsure: "false" })).toEqual({
      choice: { change: "common", unsure: false },
      unreadable: [],
    });
    expect(readClass({ change: ["common", "common"], unsure: "yes" }).unreadable).toEqual(["change", "unsure"]);
    expect(comparisonCasesHref("c", "a", { variant: 3 })).toBe("/variant-comparisons/c/cases?side=a&variant=3");
  });

  it("has one spelling for each list, and refuses a contradiction", () => {
    expect(readClass({ change: "common", unsure: "true" })).toEqual({ choice: { unsure: true }, unreadable: [] });
    expect(readClass({ change: "only_in_b", unsure: "false" })).toEqual({
      choice: { change: "only_in_b" },
      unreadable: [],
    });
    expect(readClass({ change: "only_in_b", unsure: "true" }).unreadable).toEqual(["unsure"]);
  });

  it("does not read as a change when a side selects no case", () => {
    const of = (a: number, b: number, reads = true) =>
      mayReadAsChange({ reads_as_change: reads, totals_a: { selected: a }, totals_b: { selected: b } });
    expect([of(1, 1), of(0, 1), of(1, 0), of(1, 1, false)]).toEqual([true, false, false, false]);
  });
});

describe("the filter in the address", () => {
  it("reads what it writes, with repeated names and an offset", () => {
    const filter = {
      from: "2026-03-02T00:00:00+01:00",
      to: "2026-03-03T00:00:00Z",
      starts_with: ["Register", "A & B"],
      ends_with: ["Close"],
    };
    const params = filterParams(filter);
    expect(params.toString()).toContain("%2B01%3A00");
    const query = {
      from: params.get("from")!,
      to: params.get("to")!,
      starts_with: params.getAll("starts_with"),
      ends_with: "Close",
    };
    expect(readFilter(query)).toEqual({ filter, unreadable: [] });
  });

  it.each([
    [{ from: "yesterday" }, ["From"]],
    [{ from: "2026-02-30T00:00:00Z" }, ["From"]],
    [{ to: "2026-03-02T00:00:00" }, ["To"]],
    [{ to: ["2026-03-02T00:00:00Z", "2026-03-03T00:00:00Z"] }, ["To"]],
    [{ from: "2026-03-02T00:00:00.000002Z", to: "2026-03-02T00:00:00.000002Z" }, ["To"]],
    [{ starts_with: "" }, ["First step"]],
    [{ ends_with: Array.from({ length: 51 }, (_, i) => `a${i}`) }, ["Last step"]],
  ])("names the control of an unreadable value %#", (query, controls) => {
    expect(readFilter(query).unreadable).toEqual(controls);
  });

  it("links to the cases without a lone question mark", () => {
    expect(casesHref("g", NO_FILTER)).toBe("/variants/g/cases");
    expect(casesHref("g", NO_FILTER, { variant: 3 })).toBe("/variants/g/cases?variant=3");
  });
});

describe("times in the form", () => {
  it("are UTC, and keep microseconds", () => {
    expect(timeFromField("2026-03-02")).toBe("2026-03-02T00:00:00Z");
    expect(timeFromField(" 2026-03-02 09:05 ")).toBe("2026-03-02T09:05:00Z");
    expect(timeFromField("2026-03-02 09:05:07.000001")).toBe("2026-03-02T09:05:07.000001Z");
    expect(timeFromField("2026-13-02")).toBeNull();
    expect(timeFromField("soon")).toBeNull();
    expect(timeToField("2026-03-02T09:05:07.000001Z")).toBe("2026-03-02 09:05:07.000001");
    expect(timeToField("2026-03-02T01:00:00+01:00")).toBe("2026-03-02 00:00:00");
  });
});

describe("a filter in words", () => {
  it("shows the boundary that is applied, with microseconds only when there are any", () => {
    const words = describeFilter({
      ...NO_FILTER,
      from: "2026-03-02T09:00:00.000001Z",
      to: "2026-03-03T01:00:00.000+01:00",
    });
    expect(words).toBe(
      "started at or after 2026-03-02\u00a009:00:00.000001\u00a0UTC, started before 2026-03-03\u00a0UTC",
    );
  });
});

describe("figures", () => {
  it("shows a share above zero that rounds to 0% as <0.1%", () => {
    // 1 of 3,000 is 0.033%; 1 of 2,000 is 0.05%, which rounds up to 0.1%.
    expect(variantShare(1, 3000)).toBe("<0.1%");
    expect(variantShare(1, 2000)).toBe("0.1%");
    expect(variantShare(0, 3000)).toBe("0%");
    expect(variantShare(1, 8)).toBe("12.5%");
  });

  it("shows a share under the whole that rounds to 100% as >99.9%", () => {
    // 9,999 of 10,000 is 99.99%; 1,999 of 2,000 is 99.95%, which rounds up to 100%.
    expect(variantShare(9999, 10000)).toBe(">99.9%");
    expect(variantShare(1999, 2000)).toBe(">99.9%");
    expect(variantShare(999, 1000)).toBe("99.9%");
    expect(variantShare(10000, 10000)).toBe("100%");
  });

  it("counts repetitions in words", () => {
    expect([2, 3, 4, 11, 12, 13, 21, 22].map(ordinal)).toEqual([
      "2nd",
      "3rd",
      "4th",
      "11th",
      "12th",
      "13th",
      "21st",
      "22nd",
    ]);
  });
});
