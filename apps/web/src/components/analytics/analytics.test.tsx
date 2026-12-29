import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MetricView } from "@/lib/api";
import { RequestAnalytics } from "@/app/models/[id]/analytics/RequestAnalytics";

import { MetricPanel } from "./MetricPanel";
import { completionPolicy } from "./text";

const EDGES = [0, 1e6, 6e7, 6e8, 3.6e9, 2.88e10, 8.64e10, 6.048e11, 2.592e12];
const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  push.mockReset();
});

const measured: MetricView = {
  available: true,
  reason: null,
  considered: 8,
  eligible: 3,
  excluded: { open: 3, missing_start: 0, undetermined: 1, single_event: 1 },
  distribution: {
    count: 3,
    zero: 0,
    min_us: 5_400_000_000,
    max_us: 7_200_000_000,
    median_us: 7_200_000_000,
    mean_us: 6_600_000_000,
    p90_us: 7_200_000_000,
    p95_us: 7_200_000_000,
    total_us: "19800000000",
    histogram: [0, 0, 0, 0, 3, 0, 0, 0, 0],
  },
};

describe("MetricPanel", () => {
  it("says what was measured, what was left out and why, then the figures", () => {
    render(<MetricPanel metric={measured} unit="cases" edges={EDGES} label="Case throughput" />);
    expect(
      screen.getByText(
        "3 of 8 cases measured; left out: 3 open: the last event is not a finished end activity; 1 undetermined: events tied at the first or last instant; 1 a single event: no span to measure",
      ),
    ).toBeTruthy();
    expect(screen.getByText("Median").nextElementSibling?.textContent).toBe("2 h");
    expect(screen.getByText("Mean").nextElementSibling?.textContent).toBe("1 h 50 min");
    const histogram = screen.getByRole("table", { name: "Case throughput: count per duration" });
    const row = within(histogram).getByRole("row", { name: /1 h to under 8 h/ });
    expect(row.textContent).toContain("3");
  });

  it("states why a measure is unavailable instead of showing zeros", () => {
    render(
      <MetricPanel
        metric={{ available: false, reason: "no_start_events", considered: 0, eligible: 0, excluded: {}, distribution: null }}
        unit="observations"
        label="Processing time"
      />,
    );
    expect(screen.getByText(/The log records no start events for this activity/)).toBeTruthy();
    expect(screen.queryByText("Median")).toBeNull();
  });
});

describe("the completion policy in words", () => {
  it("names the end and start activities, or says none was declared", () => {
    expect(completionPolicy({ completion: { end_activities: [], start_activities: [] } })).toBe(
      "No completion policy: every case is undetermined",
    );
    expect(completionPolicy({ completion: { end_activities: ["Close"], start_activities: ["Open"] } })).toBe(
      "Complete: a case whose last event is a finished Close, and that begins with Open",
    );
  });
});

describe("RequestAnalytics", () => {
  it("sends the declared policy and opens the result", async () => {
    const fetch = vi.fn(
      async () =>
        new Response(JSON.stringify({ id: "job", status: "completed", result_id: "result-1" }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(
      <RequestAnalytics
        modelId="model-1"
        ends={[{ name: "Close", cases: 95 }, { name: "Reopen", cases: 5 }]}
        starts={[{ name: "Register", cases: 100 }]}
      />,
    );
    expect(screen.queryByRole("group", { name: "Start activities (optional)" })).toBeNull();
    await userEvent.click(screen.getByRole("checkbox", { name: /Close/ }));
    await userEvent.click(screen.getByRole("checkbox", { name: /Register/ }));
    await userEvent.click(screen.getByRole("radio", { name: /Ignore resources/ }));
    await userEvent.click(screen.getByRole("button", { name: "Compute analytics" }));
    const [path, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
    expect(path).toBe("/api/v1/models/model-1/analytics");
    expect(JSON.parse(init.body as string)).toEqual({
      end_activities: ["Close"],
      start_activities: ["Register"],
      resources: "ignore",
    });
    expect(push).toHaveBeenCalledWith("/analytics/result-1");
  });
});

describe("ExecutionTable waiting cell", () => {
  const event = { event_id: "e", timestamp: "2026-12-01T10:00:00Z" };
  const row = (previous_completion: unknown) => ({
    case_id: "C-1",
    activity: "Ship goods",
    status: "paired",
    reason: null,
    start: { ...event, event_id: "s" },
    complete: { ...event, event_id: "c" },
    duration_us: 60_000_000,
    previous_completion,
    waiting_us: 3_600_000_000,
  });

  async function table(items: unknown[], resource_names = "recorded") {
    vi.resetModules();
    const getPresentation = vi.fn(async () => ({ resource_names }));
    vi.doMock("@/lib/api", () => ({ getPresentation }));
    vi.doMock("@/lib/usePaged", () => ({
      usePaged: () => ({ items, next: null, loading: false, error: null, loadMore: vi.fn() }),
    }));
    const { ExecutionTable } = await import("@/app/analytics/[id]/activities/[nodeId]/ExecutionTable");
    render(<ExecutionTable path="/x" status={null} />);
    return getPresentation;
  }

  it("says that resources are pseudonyms when the API says so", async () => {
    await table([], "pseudonymised");
    expect(await screen.findByText(/Pseudonyms are not anonymity/)).toBeTruthy();
  });

  it("says nothing about pseudonyms when names are shown as recorded", async () => {
    const read = await table([]);
    await act(async () => {});
    expect(read).toHaveBeenCalled();
    expect(screen.queryByText(/pseudonym/i)).toBeNull();
  });

  it("states the time of the earlier completion without naming an activity the API did not give", async () => {
    // The API sends previous_completion with activity and resource null.
    await table([row({ event_id: "p", activity: null, timestamp: "2026-12-01T09:00:00Z", resource: null })]);
    expect(screen.getByText(/from the previous completion at 2026-12-01 09:00:00 UTC/)).toBeTruthy();
    expect(screen.queryByText(/Ship goods completed/)).toBeNull();
    expect(screen.getByText(/previous completion/).closest("tr")?.textContent).not.toMatch(/from Ship goods/);
  });

  it("names the earlier execution's activity and resource when the API gives them", async () => {
    await table([row({ event_id: "p", activity: "Pick goods", timestamp: "2026-12-01T09:00:00Z", resource: "ana" })]);
    expect(screen.getByText(/from Pick goods completed 2026-12-01 09:00:00 UTC · ana/)).toBeTruthy();
  });

  it("shows no source when there is no earlier execution", async () => {
    await table([{ ...row(null), waiting_us: null }]);
    expect(screen.queryByText(/completed 2026/)).toBeNull();
  });
});
