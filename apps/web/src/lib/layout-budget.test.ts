import { describe, expect, it } from "vitest";

import { fitsMainThread, MAIN_THREAD_LAYOUT_BUDGET, mainThreadBudgetFromEnv } from "./layout-budget";

describe("the main-thread layout budget (F-13)", () => {
  it("defaults to a small view, far below the graph-view budget", () => {
    expect(mainThreadBudgetFromEnv({})).toEqual({ maxActivities: 60, maxTransitions: 200 });
    expect(mainThreadBudgetFromEnv({})).toEqual(MAIN_THREAD_LAYOUT_BUDGET);
  });

  it("reads each limit from the environment on its own, and 0 turns the fallback off", () => {
    expect(mainThreadBudgetFromEnv({ PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES: "25" })).toEqual({
      maxActivities: 25,
      maxTransitions: 200,
    });
    expect(
      mainThreadBudgetFromEnv({
        PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES: "0",
        PULSE_MAIN_THREAD_LAYOUT_MAX_TRANSITIONS: "0",
      }),
    ).toEqual({ maxActivities: 0, maxTransitions: 0 });
    expect(mainThreadBudgetFromEnv({ PULSE_MAIN_THREAD_LAYOUT_MAX_TRANSITIONS: "" })).toEqual(MAIN_THREAD_LAYOUT_BUDGET);
  });

  it.each(["-1", "1.5", "ten", " 5", "05", "2147483648", "99999999999"])(
    "refuses the setting %j, naming the variable",
    (raw) => {
      expect(() => mainThreadBudgetFromEnv({ PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES: raw })).toThrow(
        /PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES must be a whole number/,
      );
    },
  );

  it("fits a view within both limits only", () => {
    const budget = { maxActivities: 60, maxTransitions: 200 };
    expect(fitsMainThread(budget, 60, 200)).toBe(true);
    expect(fitsMainThread(budget, 61, 10)).toBe(false);
    expect(fitsMainThread(budget, 10, 201)).toBe(false);
  });
});
