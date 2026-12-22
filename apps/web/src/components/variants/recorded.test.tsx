/** The states that have recordings of their own: nothing left out, a recorded order, no variants. */
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { callApi } from "@/lib/client";
import { NO_FILTER } from "@/lib/variants";
import plain from "@/test/variants/grouping-plain.json";
import emptyRanking from "@/test/variants/ranking-empty.json";
import orderedRanking from "@/test/variants/ranking-order-dependent.json";
import orderedVariant from "@/test/variants/variant-order-dependent.json";

import VariantsPage from "../../app/variants/[id]/page";
import VariantPage from "../../app/variants/[id]/variants/[number]/page";
import { Ranking } from "./Ranking";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });
const last = (page: object) => ({ ...page, next_cursor: null });

describe("a grouping that leaves nothing out", () => {
  it("shows no line about exclusions or order (AC-11)", async () => {
    vi.mocked(apiGet).mockImplementation((async (path: string) => {
      if (path.includes("/activities")) return ok({ items: [], next_cursor: null });
      if (path.includes("/datasets/")) return ok({ name: "Sample", version: 1 });
      return ok(plain);
    }) as typeof apiGet);
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(await VariantsPage({ params: Promise.resolve({ id: "g" }), searchParams: Promise.resolve({}) }));
    const rules = screen.getByRole("region", { name: "What counts" });
    expect(within(rules).getByText("A step is a completed activity, in the order of the source file")).toBeTruthy();
    expect(within(rules).queryByRole("listitem")).toBeNull();
    expect(within(rules).queryByRole("link")).toBeNull();
  });
});

describe("a grouping that leaves something out", () => {
  it("says what was left out, with both totals of cases (AC-11)", async () => {
    // The numbers of variant-fixtures/filters, counted by hand: F3 and F6 each have a start,
    // F6 has nothing else, and Wait never completes.
    const grouping = {
      ...plain,
      cases: 7,
      cases_with_steps: 6,
      cases_with_other_events: 2,
      other_events: [{ lifecycle: "start", events: 2 }],
      activities_never_completed: 1,
      order_dependent_cases: 1,
    };
    vi.mocked(apiGet).mockImplementation((async (path: string) => {
      if (path.includes("/activities")) {
        return ok({ items: [{ number: 1, activity: "Wait", steps: 0, other_events: 1 }], next_cursor: null });
      }
      if (path.includes("/datasets/")) return ok({ name: "Sample", version: 1 });
      return ok(grouping);
    }) as typeof apiGet);
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(await VariantsPage({ params: Promise.resolve({ id: "g" }), searchParams: Promise.resolve({}) }));

    expect(screen.getByRole("link", { name: "6" }).getAttribute("href")).toBe("/variants/g/cases?without_steps=false");
    expect(screen.getByRole("link", { name: "7" }).getAttribute("href")).toBe("/variants/g/cases");
    const rules = screen.getByRole("region", { name: "What counts" });
    expect(within(rules).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "2 events in 2 cases are not steps: 2 start",
      "1 case has no completed activity and belongs to no variant",
      "Never completed: Wait",
      "1 case has different activities at the same instant. Another order in the source file could put it in another variant",
    ]);
    expect(within(rules).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual([
      "/variants/g/cases?with_other_events=true",
      "/variants/g/cases?without_steps=true",
      "/variants/g/cases?order_dependent=true",
    ]);
  });
});

describe("order-dependent cases", () => {
  it("make a ranking row read as recorded, with their number linked", async () => {
    vi.mocked(callApi).mockResolvedValue(last(orderedRanking));
    render(<Ranking groupingId="g" filter={NO_FILTER} onClear={() => {}} onStatus={() => {}} />);
    const table = await screen.findByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Order-dependent cases" })).toBeTruthy();
    const marked = orderedRanking.items.filter((item) => item.order_dependent_cases > 0);
    expect(marked.length).toBeGreaterThan(0);
    expect(within(table).getAllByText("Recorded as")).toHaveLength(marked.length);
    const links = within(table)
      .getAllByRole("link")
      .filter((link) => link.getAttribute("href")!.includes("order_dependent=true"));
    // Variants 1, 4 and 2 in ranking order, each with one such case.
    expect(links.map((link) => [link.textContent, link.getAttribute("href")])).toEqual([
      ["1", "/variants/g/cases?variant=1&order_dependent=true"],
      ["1", "/variants/g/cases?variant=4&order_dependent=true"],
      ["1", "/variants/g/cases?variant=2&order_dependent=true"],
    ]);
    expect(document.body.textContent).not.toContain("ran as");
  });

  it("make the page of one variant read as recorded", async () => {
    vi.mocked(apiGet).mockImplementation((async (path: string) =>
      path.includes("/variants/") ? ok(orderedVariant) : ok(plain)) as typeof apiGet);
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    const params = Promise.resolve({ id: "g", number: String(orderedVariant.number) });
    render(await VariantPage({ params, searchParams: Promise.resolve({}) }));
    expect(screen.getByRole("heading", { name: "Recorded as" })).toBeTruthy();
    const link = screen.getByRole("link", { name: /order-dependent case/ });
    expect(link.textContent).toContain(String(orderedVariant.order_dependent_cases));
    expect(link.getAttribute("href")).toBe(
      `/variants/g/cases?variant=${orderedVariant.number}&order_dependent=true`,
    );
  });
});

describe("a grouping without variants", () => {
  it("says why instead of showing an empty table", async () => {
    vi.mocked(callApi).mockResolvedValue(emptyRanking);
    // The recording is the answer to a filter that selects no case.
    const filter = { ...NO_FILTER, from: "2030-01-01T00:00:00Z" };
    render(<Ranking groupingId="g" filter={filter} onClear={() => {}} onStatus={() => {}} />);
    expect(await screen.findByText("No case is selected by this filter")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
