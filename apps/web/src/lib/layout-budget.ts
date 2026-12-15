/**
 * How large a view the page may arrange on its own main thread (F-13, ADR-0024).
 *
 * Layouts run in a Web Worker. Where none can start, or one fails, the same engine runs on
 * the main thread, which stops the page from answering while it works. That fallback is
 * kept to small views: on the reference machine (Apple M5, Node 24) ELK arranged 60
 * activities and 192 transitions in a median of 37 ms, and 300 and 1,117 in 298 ms; a
 * phone several times slower would freeze for a second or more at the larger size. Larger
 * views are offered as the list instead. This budget is separate from, and much smaller
 * than, the graph-view budget of the API (ADR-0025).
 *
 * A plain module, not a client one: the explore page reads the environment on the server
 * and hands the values to the explorer.
 */

export type MainThreadBudget = { maxActivities: number; maxTransitions: number };

export const MAIN_THREAD_LAYOUT_BUDGET: MainThreadBudget = { maxActivities: 60, maxTransitions: 200 };

const VARIABLES = {
  maxActivities: "PULSE_MAIN_THREAD_LAYOUT_MAX_ACTIVITIES",
  maxTransitions: "PULSE_MAIN_THREAD_LAYOUT_MAX_TRANSITIONS",
} as const;

const COUNT = /^(0|[1-9][0-9]{0,9})$/;

/**
 * The budget set in the environment, each limit defaulting on its own. 0 turns the
 * main-thread fallback off. A value that is not a whole number stops the page with a
 * message naming the variable, rather than being guessed at.
 */
export function mainThreadBudgetFromEnv(env: Record<string, string | undefined>): MainThreadBudget {
  const read = (field: keyof MainThreadBudget): number => {
    const raw = env[VARIABLES[field]];
    if (raw === undefined || raw === "") return MAIN_THREAD_LAYOUT_BUDGET[field];
    const value = COUNT.test(raw) ? Number(raw) : Number.NaN;
    if (!Number.isSafeInteger(value) || value > 2 ** 31 - 1) {
      throw new Error(`${VARIABLES[field]} must be a whole number from 0 to 2147483647, not ${JSON.stringify(raw)}`);
    }
    return value;
  };
  return { maxActivities: read("maxActivities"), maxTransitions: read("maxTransitions") };
}

/** Whether a view of this size may be arranged on the main thread. */
export function fitsMainThread(budget: MainThreadBudget, activities: number, transitions: number): boolean {
  return activities <= budget.maxActivities && transitions <= budget.maxTransitions;
}
