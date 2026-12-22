import { describe, expect, it } from "vitest";

import {
  casesHref,
  describeFilter,
  filterParams,
  NO_FILTER,
  ordinal,
  readFilter,
  timeFromField,
  timeToField,
  variantShare,
} from "./variants";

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
      "started at or after 2026-03-02 09:00:00.000001 UTC, started before 2026-03-03 00:00:00 UTC",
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
