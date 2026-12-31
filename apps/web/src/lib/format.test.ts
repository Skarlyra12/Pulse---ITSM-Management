import { describe, expect, it } from "vitest";

import { duration, exactDuration, share, shortDuration } from "./format";

describe("duration", () => {
  it.each([
    [0, "0 s"],
    [1, "1 µs"],
    [999, "999 µs"],
    [1_000, "1 ms"],
    [850_400, "850 ms"],
    [1_000_000, "1 s"],
    [1_500_000, "1.5 s"],
    [2_000_003, "2 s"],
    [59_960_000, "1 min"], // rounds up across the unit boundary
    [270_000_000, "4 min 30 s"],
    [3_600_000_000, "1 h"],
    [7_500_000_000, "2 h 5 min"],
    [86_399_000_000, "1 d"],
    [273_600_000_000, "3 d 4 h"],
    [34_560_000_000_000, "400 d"],
  ])("writes %i µs as %s", (value, text) => {
    expect(duration(value)).toBe(text);
  });
});

describe("exactDuration", () => {
  it.each([
    [3_600_000_001, "1 h 1 µs"],
    [3_599_999_999, "59 min 59 s 999 ms 999 µs"],
    [14_420_000_000, "4 h 20 s"],
    [260_940_000_000, "3 d 29 min"],
    [5_430_000_000, "1 h 30 min 30 s"],
    [0, "0 s"],
  ])("writes every unit of %i µs that is not zero: %s", (value, text) => {
    expect(exactDuration(value)).toBe(text);
  });
});

describe("share", () => {
  it("rounds exact counts to tenths of a percent", () => {
    expect(share(1, 8)).toBe("12.5%");
    expect(share(0, 3)).toBe("0%");
    expect(share(2, 3)).toBe("66.7%");
    expect(share(3, 3)).toBe("100%");
    expect(share(1, 0)).toBe("-");
  });
});

describe("shortDuration", () => {
  it.each([
    [0, "0 s"],
    [7, "<1 ms"],
    [850_400, "850 ms"],
    [12_400_000, "12 s"],
    [3_180_000_000, "53 min"],
    [8_280_000_000, "2.3 h"],
    [50_400_000_000, "14 h"],
    [95_040_000_000, "1.1 d"],
    [2_160_000_000_000, "25 d"],
    [999_600, "1 s"],
    [59_600_000, "1 min"],
    [3_590_000_000, "1.0 h"],
    [86_100_000_000, "1.0 d"],
  ])("writes %i µs as %s", (value, text) => {
    expect(shortDuration(value)).toBe(text);
  });
});
