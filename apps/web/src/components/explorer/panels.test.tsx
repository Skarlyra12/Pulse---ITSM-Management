import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";

import type { GraphView, Selection, ViewTooLarge } from "@/lib/explorer";
import type { Layout } from "@/lib/layout";
import { computeLayout } from "@/lib/layout-engine";
import partialJson from "@/test/four-incidents.min-activity-3.view.json";
import completeJson from "@/test/four-incidents.view.json";

import { ActivitySearch } from "./ActivitySearch";
import { ElementList } from "./ElementList";
import { FilterBar } from "./FilterBar";
import { toFlow } from "./GraphCanvas";
import { Inspector } from "./Inspector";
import { TooLarge } from "./TooLarge";
import { ViewStatus } from "./ViewStatus";

// Real responses of the API for the brief's four-incident example (see src/test).
const complete = completeJson as GraphView;
const partial = partialJson as GraphView;
const MODEL = complete.model_id;
const id = (view: GraphView, name: string) => view.activities.find((a) => a.activity === name)!.id;
const transition = (from: string, to: string) =>
  complete.transitions.find((t) => t.source === id(complete, from) && t.target === id(complete, to))!;
const text = (element: HTMLElement | null | undefined) => element?.textContent ?? "";

afterEach(cleanup);

describe("FilterBar", () => {
  it("applies whole-number thresholds", async () => {
    const onApply = vi.fn();
    render(<FilterBar value={{ minActivity: 1, minTransition: 1 }} onApply={onApply} />);
    const field = screen.getByLabelText("Hide transitions observed fewer times than");
    await userEvent.clear(field);
    await userEvent.type(field, "3");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(onApply).toHaveBeenCalledWith({ minActivity: 1, minTransition: 3 });
  });

  it.each(["0", "2.5", "x", "", "1e3", "007", "2147483648"])("refuses %j without asking the API", async (value) => {
    const onApply = vi.fn();
    render(<FilterBar value={{ minActivity: 1, minTransition: 1 }} onApply={onApply} />);
    const field = screen.getByLabelText("Hide activities with fewer events than");
    await userEvent.clear(field);
    if (value) await userEvent.type(field, value);
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(onApply).not.toHaveBeenCalled();
    const alert = screen.getByRole("alert");
    expect(text(alert)).toContain("whole numbers from 1 to 2,147,483,647");
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(field.getAttribute("aria-describedby")).toBe(alert.id);
  });

  it("resets to the complete model, and only when something is hidden", async () => {
    const onApply = vi.fn();
    const { rerender } = render(<FilterBar value={{ minActivity: 1, minTransition: 1 }} onApply={onApply} />);
    const reset = () => screen.getByRole<HTMLButtonElement>("button", { name: "Show the complete model" });
    expect(reset().disabled).toBe(true);
    rerender(<FilterBar value={{ minActivity: 3, minTransition: 2 }} onApply={onApply} />);
    // Thresholds set elsewhere (a suggestion, a shared URL) show in the fields.
    expect(screen.getByLabelText<HTMLInputElement>("Hide activities with fewer events than").value).toBe("3");
    await userEvent.click(reset());
    expect(onApply).toHaveBeenCalledWith({ minActivity: 1, minTransition: 1 });
  });
});

describe("ViewStatus", () => {
  it("says when the drawing is the whole model", () => {
    render(<ViewStatus view={complete} />);
    const status = text(screen.getByRole("status"));
    expect(status).toContain("Complete model");
    expect(status).toContain("All 4 activities and 5 transitions are shown");
    expect(status).toContain("15 events in 4 cases");
  });

  it("says exactly what a filter hides, and keeps the model's own totals", () => {
    render(<ViewStatus view={partial} />);
    const status = text(screen.getByRole("status"));
    expect(status).toContain("Partial view");
    expect(status).toContain("3 of 4 activities and 2 of 5 transitions are shown");
    expect(status).toContain("1 activity with fewer than 3 events");
    expect(status).toContain("3 transitions to or from a hidden activity");
    expect(status).not.toContain("observed fewer than");
    expect(status).toContain("Counts are the complete model's: 15 events in 4 cases");
  });
});

describe("TooLarge", () => {
  // The API's answer for this model under a budget of two activities (integration test).
  const refusal: ViewTooLarge = {
    type: "urn:pulse:problem:graph-view-too-large",
    title: "Graph view too large",
    status: 422,
    visible_activities: 4,
    visible_transitions: 5,
    max_activities: 2,
    max_transitions: 1500,
    suggested_filter: { min_activity_occurrences: 5, min_transition_occurrences: 1 },
    suggested_visible_activities: 1,
    suggested_visible_transitions: 0,
  };

  it("refuses to cut the graph and offers the server's filter and the tables", async () => {
    const onApply = vi.fn();
    render(<TooLarge refusal={refusal} modelId={MODEL} onApply={onApply} />);
    const alert = text(screen.getByRole("alert"));
    expect(alert).toContain("leave 4 activities and 5 transitions");
    expect(alert).toContain("draws at most 2 activities and 1,500 transitions");
    expect(alert).toContain("Nothing has been cut");
    expect(screen.getByRole("link", { name: "Open the ranked tables" }).getAttribute("href")).toBe(`/models/${MODEL}`);
    const apply = screen.getByRole("button", { name: /at least 5 events/ });
    expect(text(apply)).toContain("(1 activity, 0 transitions)");
    await userEvent.click(apply);
    expect(onApply).toHaveBeenCalledWith(5, 1);
  });

  it("offers no filter when every filter that fits would show nothing", () => {
    const empty = { ...refusal, suggested_visible_activities: 0, suggested_visible_transitions: 0 };
    render(<TooLarge refusal={empty} modelId={MODEL} onApply={vi.fn()} />);
    expect(screen.queryByRole("button")).toBeNull();
    expect(text(screen.getByRole("alert"))).toContain("No threshold fits and still shows an activity");
    expect(screen.getByRole("link", { name: "Open the ranked tables" })).toBeTruthy();
  });
});

describe("Inspector", () => {
  const renderInspector = (view: GraphView, selection: Selection, onSelect = vi.fn()) =>
    render(<Inspector view={view} modelId={MODEL} selection={selection} onSelect={onSelect} />);
  const fact = (panel: HTMLElement, label: string) => text(within(panel).getByText(label).nextElementSibling as HTMLElement);

  it("shows an activity's persisted counts and links them to their events", () => {
    renderInspector(complete, { kind: "activity", id: id(complete, "Assign") });
    const panel = screen.getByRole("complementary", { name: "Selected activity" });
    expect(within(panel).getByRole("heading", { name: "Assign" })).toBeTruthy();
    expect([fact(panel, "Events"), fact(panel, "Cases"), fact(panel, "Starts a case")]).toEqual(["5", "4", "0"]);
    expect(within(panel).getByRole("link", { name: "The 5 events behind this count" }).getAttribute("href")).toBe(
      `/models/${MODEL}/activities/${id(complete, "Assign")}`,
    );
    expect(within(panel).getByRole("button", { name: "Escalate 1" })).toBeTruthy(); // comes from
  });

  it("counts what the filter hides around an activity", () => {
    renderInspector(partial, { kind: "activity", id: id(partial, "Assign") });
    expect(screen.getByText(/Hidden by the filter: 1 incoming transition and 1 outgoing transition/)).toBeTruthy();
  });

  it("describes a transition as an observed succession and links its event pairs", async () => {
    const onSelect = vi.fn();
    const rework = transition("Escalate", "Assign");
    renderInspector(complete, { kind: "transition", id: rework.id }, onSelect);
    const panel = screen.getByRole("complementary", { name: "Selected transition" });
    expect(within(panel).getByRole("heading", { name: "Escalate → Assign" })).toBeTruthy();
    expect(text(panel)).toContain("not a cause");
    expect(within(panel).getByRole("link", { name: "The 1 event pair behind this count" }).getAttribute("href")).toBe(
      `/models/${MODEL}/transitions/${rework.id}`,
    );
    await userEvent.click(within(panel).getByRole("button", { name: "Select Assign" }));
    expect(onSelect).toHaveBeenCalledWith({ kind: "activity", id: id(complete, "Assign") });
  });

  it("lists observed start and end activities when nothing is selected", () => {
    renderInspector(complete, null);
    expect(screen.getByRole("button", { name: "Open 4 cases" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Resolve 4 cases" })).toBeTruthy();
  });

  it("keeps a selection the filter hides, and says so", async () => {
    const onSelect = vi.fn();
    renderInspector(partial, { kind: "activity", id: id(complete, "Escalate") }, onSelect);
    expect(screen.getByRole("heading", { name: "Hidden by the filter" })).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Clear the selection" }));
    expect(onSelect).toHaveBeenCalledWith(null);
  });
});

describe("ElementList", () => {
  it("lists the whole view, most frequent first, with the selection pressed", async () => {
    const onSelect = vi.fn();
    render(<ElementList view={complete} selection={{ kind: "activity", id: id(complete, "Assign") }} onSelect={onSelect} />);
    const [activities, transitions] = screen.getAllByRole("table");
    const rows = within(activities!).getAllByRole("row").slice(1);
    expect(rows.map((r) => text(within(r).getByRole("button")))).toEqual(["Assign", "Open", "Resolve", "Escalate"]);
    expect(within(rows[0]!).getByRole("button").getAttribute("aria-pressed")).toBe("true");
    expect(within(transitions!).getAllByRole("row")).toHaveLength(1 + complete.transitions.length);
    await userEvent.click(within(transitions!).getByRole("button", { name: "Escalate → Assign" }));
    expect(onSelect).toHaveBeenCalledWith({ kind: "transition", id: transition("Escalate", "Assign").id });
  });
});

describe("ActivitySearch", () => {
  it("finds activities by name and picks the first match with Enter", async () => {
    const onSelect = vi.fn();
    render(<ActivitySearch view={complete} onSelect={onSelect} />);
    const field = screen.getByRole<HTMLInputElement>("searchbox", { name: "Find an activity" });
    await userEvent.type(field, "es");
    const matches = screen.getByRole("list", { name: "Matching activities" });
    expect(within(matches).getAllByRole("button").map(text)).toEqual(["Escalate", "Resolve"]);
    await userEvent.keyboard("{Enter}");
    expect(onSelect).toHaveBeenCalledWith({ kind: "activity", id: id(complete, "Escalate") });
    expect(field.value).toBe("");
  });

  it("says when nothing matches, and clears with Escape", async () => {
    render(<ActivitySearch view={complete} onSelect={vi.fn()} />);
    const field = screen.getByRole<HTMLInputElement>("searchbox");
    await userEvent.type(field, "zzz");
    expect(screen.getByText("No activity in this view matches")).toBeTruthy();
    await userEvent.keyboard("{Escape}");
    expect(field.value).toBe("");
  });
});

describe("toFlow", () => {
  let layout: Layout;
  beforeAll(async () => {
    layout = await computeLayout(
      complete.activities.map((a) => ({ id: a.id, label: a.activity, detail: "", starts: a.starts })),
      complete.transitions.map((t) => ({ id: t.id, source: t.source, target: t.target, occurrences: t.occurrences })),
    );
  });

  it("draws every activity and transition with the model's identities and counts", () => {
    const { nodes, edges } = toFlow(complete, layout, null);
    expect(nodes.map((n) => n.id).sort()).toEqual(complete.activities.map((a) => a.id).sort());
    expect(edges.map((e) => [e.id, e.source, e.target, e.data!.label])).toEqual(
      complete.transitions.map((t) => [t.id, t.source, t.target, String(t.occurrences)]),
    );
    expect(nodes.find((n) => n.id === id(complete, "Open"))!.ariaLabel).toBe("Open: 4 events in 4 cases, starts 4 cases");
    expect(edges.find((e) => e.id === transition("Escalate", "Assign").id)!.ariaLabel).toBe(
      "Escalate to Assign: observed 1 time in 1 case",
    );
    expect(edges.every((e) => !e.data!.dimmed && e.data!.points.length >= 2)).toBe(true);
  });

  it("orders activities as they are read in the drawing, for the keyboard", () => {
    const rank = (n: { position: { x: number; y: number } }) => [n.position.x, n.position.y];
    const order = toFlow(complete, layout, null).nodes.map(rank);
    expect(order).toEqual([...order].sort((a, b) => a[0]! - b[0]! || a[1]! - b[1]!));
    expect(toFlow(complete, layout, null).nodes[0]!.data.label).toBe("Open");
  });

  it("keeps a selected activity and its neighbours in focus", () => {
    const { nodes, edges } = toFlow(complete, layout, { kind: "activity", id: id(complete, "Open") });
    expect(nodes.filter((n) => n.data.dimmed).map((n) => n.data.label).sort()).toEqual(["Escalate", "Resolve"]);
    expect(nodes.find((n) => n.selected)!.id).toBe(id(complete, "Open"));
    expect(edges.filter((e) => !e.data!.dimmed)).toHaveLength(1); // Open → Assign
  });

  it("thickens edges with their counts, from the thinnest to the most frequent", () => {
    const widths = toFlow(complete, layout, null).edges.map((e) => e.data!.width);
    expect(Math.min(...widths)).toBe(1);
    expect(Math.max(...widths)).toBe(4);
  });

  it("anchors a self-loop on its node's corner instead of a route", () => {
    const assign = id(complete, "Assign");
    const looped = { ...complete, transitions: [...complete.transitions, { id: "loop", source: assign, target: assign, occurrences: 2, cases: 1 }] };
    const placed = layout.nodes.find((n) => n.id === assign)!;
    const loop = toFlow(looped, layout, null).edges.find((e) => e.id === "loop")!;
    expect(loop.data!.corner).toEqual({ x: placed.x + placed.width, y: placed.y });
    expect(loop.data!.points).toEqual([]);
  });
});
