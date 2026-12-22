import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import ClusteringPage from "@/app/variant-clusterings/[id]/page";
import { apiGet, type VariantClustering } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import members2 from "@/test/variants/cluster-members-2.json";
import members3 from "@/test/variants/cluster-members-3.json";
import members from "@/test/variants/cluster-members.json";
import leftOut from "@/test/variants/clustering-left-out.json";
import tooFew from "@/test/variants/clustering-too-few.json";
import unavailable from "@/test/variants/clustering-unavailable.json";
import clustering from "@/test/variants/clustering.json";
import clusters2 from "@/test/variants/clusters-2.json";
import clusters3 from "@/test/variants/clusters-3.json";
import clusters from "@/test/variants/clusters.json";
import added from "@/test/variants/difference-added.json";
import removedLast from "@/test/variants/difference-removed-last.json";
import removed from "@/test/variants/difference-removed.json";
import replaced from "@/test/variants/difference.json";
import alone from "@/test/variants/excluded-alone.json";
import tooLong from "@/test/variants/excluded-too-long.json";
import tooRare from "@/test/variants/excluded-too-rare.json";
import dependent from "@/test/variants/ranking-order-dependent.json";
import grouping from "@/test/variants/grouping.json";

import { ClusterScope } from "./ClusterScope";
import { GroupSimilar } from "./GroupSimilar";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

// The words that would claim more than a group guarantees (AC-10).
const FORBIDDEN = /\bsame\b|\bidentical|\bequivalent|all within/i;
const claimsNothingMore = () => expect(document.body.textContent).not.toMatch(FORBIDDEN);

const BY_THRESHOLD: Record<string, [unknown, unknown]> = {
  "1": [clusters, members],
  "2": [clusters2, members2],
  "3": [clusters3, members3],
};
const DIFFERENCES: Record<number, unknown> = { 1: removedLast, 3: added, 4: removed, 5: replaced };
const EXCLUDED: Record<string, unknown> = { too_long: tooLong, too_rare: tooRare, alone };

/** The browser's requests, answered with the recorded responses. */
function answer(path: string): unknown {
  const url = new URL(path, "http://pulse.test");
  const t = url.searchParams.get("max_edits") ?? "1";
  if (url.pathname.endsWith("/clusters")) return { ...(BY_THRESHOLD[t]![0] as object), next_cursor: null };
  if (url.pathname.endsWith("/members")) return { ...(BY_THRESHOLD[t]![1] as object), next_cursor: null };
  if (url.pathname.endsWith("/excluded")) return EXCLUDED[url.searchParams.get("reason")!];
  const found = /variants\/(\d+)\/difference$/.exec(url.pathname);
  // A difference that is not recorded stays on its way.
  if (found) return DIFFERENCES[Number(found[1])] ?? new Promise(() => {});
  throw new Error(path);
}

async function renderPage(
  data: unknown,
  { query = {}, group = grouping }: { query?: Record<string, string>; group?: unknown } = {},
) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("/variant-groupings/")) return { kind: "ok", data: group };
    if (path.includes("/clusters?")) {
      const t = /max_edits=(\d)/.exec(path)![1]!;
      return { kind: "ok", data: BY_THRESHOLD[t]![0] };
    }
    return { kind: "ok", data };
  }) as typeof apiGet);
  vi.mocked(callApi).mockImplementation((async (path: string) => answer(path)) as typeof callApi);
  render(await ClusteringPage({ params: Promise.resolve({ id: "c" }), searchParams: Promise.resolve(query) }));
}

const scopeText = () => screen.getByRole("list", { name: "Variants that take part" }).textContent;
const href = (name: string | RegExp) => screen.getByRole("link", { name }).getAttribute("href");

describe("the similar variants page", () => {
  it.each([
    ["1", "1 step", "2 steps", "3 groups at 1 step"],
    ["2", "2 steps", "4 steps", `${clusters2.clusters} group${clusters2.clusters === 1 ? "" : "s"} at 2 steps`],
    ["3", "3 steps", "6 steps", `${clusters3.clusters} group${clusters3.clusters === 1 ? "" : "s"} at 3 steps`],
  ])("shows the guarantee and the scope without a click at threshold %s", async (t, within_, apart, groups) => {
    await renderPage(clustering, { query: { max_edits: t } });
    expect(
      screen.getByText(
        `Every variant is within ${within_} of the first one of its group. Two others in a group can be up to ${apart} apart.`,
      ),
    ).toBeTruthy();
    expect(scopeText()).toBe("All 7 variants take part");
    expect(screen.getByText(groups)).toBeTruthy();
    expect(screen.getByRole("link", { name: within_ }).getAttribute("aria-current")).toBe("page");
    await screen.findAllByRole("heading", { level: 3 });
    claimsNothingMore();
  });

  it("changes the threshold by links", async () => {
    await renderPage(clustering);
    expect(href("2 steps")).toBe(`/variant-clusterings/${clustering.id}?max_edits=2`);
    expect(href("3 steps")).toBe(`/variant-clusterings/${clustering.id}?max_edits=3`);
  });

  it("loads no group for an unreadable address and does not repeat the value", async () => {
    await renderPage(clustering, { query: { max_edits: "tomorrow" } });
    expect(screen.getByRole("alert").textContent).toContain("Correct the number of steps");
    expect(document.body.textContent).not.toContain("tomorrow");
    expect(callApi).not.toHaveBeenCalled();
    expect(screen.queryByRole("list", { name: "Variants that take part" })).toBeNull();
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
    expect(screen.getByRole("navigation").getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
    claimsNothingMore();
  });

  it("fetches members and differences only when a group is opened", async () => {
    await renderPage(clustering);
    const button = await screen.findByRole("button", {
      name: "Show the 4 variants in the group of variant 2",
    });
    const asked = () => vi.mocked(callApi).mock.calls.map(([path]) => path);
    expect(asked().some((path) => /members|difference/.test(path))).toBe(false);

    await userEvent.click(button);
    expect(button.getAttribute("aria-expanded")).toBe("true");
    const list = await screen.findByRole("list", { name: "Variants in the group of variant 2" });
    expect((await within(list).findByRole("list", { name: "Changes of variant 1" })).textContent).toBe(
      "removes step 4, D",
    );
    expect((await within(list).findByRole("list", { name: "Changes of variant 3" })).textContent).toBe(
      "adds D after step 4",
    );
    expect((await within(list).findByRole("list", { name: "Changes of variant 4" })).textContent).toBe(
      "removes step 3, C",
    );
    // One difference for each member but the first one, and none for the other groups.
    expect(asked().filter((path) => path.includes("/difference"))).toHaveLength(3);
    expect(asked().filter((path) => path.includes("/members")).every((path) => path.includes("representative=2"))).toBe(
      true,
    );
    expect(within(list).getByText("The first variant of this group")).toBeTruthy();
    expect(within(list).getByRole("link", { name: "3 cases" }).getAttribute("href")).toContain("variant=1");
    claimsNothingMore();
  });

  it("offers no list for a group of one variant, and links its cases", async () => {
    await renderPage(clustering);
    const groups = await screen.findByRole("list", { name: "Groups" });
    expect(within(groups).getByText(/No other variant is in this group/)).toBeTruthy();
    expect(within(groups).getByRole("link", { name: "4 cases" }).getAttribute("href")).toContain("variant=5");
    expect(within(groups).getByText("4 variants, 11 cases")).toBeTruthy();
    expect(within(groups).getByText("2 variants, 3 cases")).toBeTruthy();
  });

  /** Opens the group of variant 2 and gives its list. */
  async function open(variants: number) {
    await userEvent.click(
      await screen.findByRole("button", { name: `Show the ${variants} variants in the group of variant 2` }),
    );
    return screen.findByRole("list", { name: "Variants in the group of variant 2" });
  }
  const changesOf = async (list: HTMLElement, number: number) =>
    within(await within(list).findByRole("list", { name: `Changes of variant ${number}` }))
      .getAllByRole("listitem")
      .map((item) => item.textContent);
  const listed = (list: HTMLElement) =>
    within(list)
      .getAllByRole("link", { name: /^Variant \d/ })
      .map((link) => link.textContent);

  it("shows two members twice the threshold apart in one group", async () => {
    await renderPage(clustering);
    const list = await open(4);
    // Variant 1 (ABC) and variant 3 (ABCDD) are each one step from ABCD. Their lengths differ
    // by two, so they are two steps from each other: twice the threshold.
    expect(listed(list)).toEqual(expect.arrayContaining(["Variant 1", "Variant 3"]));
    expect(await changesOf(list, 1)).toEqual(["removes step 4, D"]);
    expect(await changesOf(list, 3)).toEqual(["adds D after step 4"]);
    const steps = (number: number) => members.items.find((item) => item.variant.number === number)!.variant.step_count;
    expect(steps(3) - steps(1)).toBe(2);
    expect(screen.getByText(/can be up to 2 steps apart/)).toBeTruthy();
    claimsNothingMore();
  });

  it.each([
    ["2", 5, ["Variant 2", "Variant 1", "Variant 3", "Variant 4", "Variant 5"]],
    ["3", 7, ["Variant 2", "Variant 1", "Variant 3", "Variant 4", "Variant 5", "Variant 6", "Variant 7"]],
  ])("opens the recorded group at threshold %s", async (t, size, names) => {
    await renderPage(clustering, { query: { max_edits: t } });
    const list = await open(size);
    expect(listed(list)).toEqual(names);
    expect(await changesOf(list, 5)).toEqual(["replaces step 2, B, with C", "replaces step 3, C, with B"]);
    const asked = vi.mocked(callApi).mock.calls.map(([path]) => path);
    expect(asked.filter((path) => path.includes("/members"))).toEqual([expect.stringContaining(`max_edits=${t}&`)]);
    claimsNothingMore();
  });

  it("does not say that the order is recorded when no case depends on it", async () => {
    expect(grouping.order_dependent_cases).toBe(0);
    await renderPage(clustering);
    await screen.findAllByRole("heading", { level: 3 });
    expect(screen.queryByText("Recorded as")).toBeNull();
    expect(screen.queryByText(/are as recorded/)).toBeNull();
  });

  it("names the variants left out as rare and as long, with links to their lists", async () => {
    await renderPage(leftOut);
    expect(scopeText()).toContain("3 of 7 variants take part: those with at least 3 cases and at most 4 steps");
    expect(scopeText()).toContain("3 variants with 4 cases are left out as rare");
    expect(scopeText()).toContain("1 variant with 2 cases is left out as long: more than 4 steps");
    expect(href("3 variants")).toBe("#left-out-too_rare");
    expect(href("1 variant")).toBe("#left-out-too_long");
    const rare = await screen.findByRole("list", { name: "Left out as rare" });
    expect(within(rare).getAllByRole("listitem", { name: "" }).length).toBeGreaterThanOrEqual(3);
    expect(await screen.findByRole("list", { name: "Left out as long" })).toBeTruthy();
    claimsNothingMore();
  });

  it.each([
    ["too many variants with few cases", unavailable, /to keep at most 2 variants/],
    ["too few variants", tooFew, /fewer than two variants have at most/],
  ])("says why there are no groups: %s", async (_name, data, reason) => {
    await renderPage(data);
    expect(screen.getByText(reason)).toBeTruthy();
    expect(screen.queryByRole("list", { name: "Groups" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
    expect(screen.queryByText(/first one of its group/)).toBeNull();
    for (const [name, part] of Object.entries(data.scope)) {
      if (name !== "taking_part" && part.variants > 0) {
        expect(await screen.findAllByRole("link", { name: /^Variant \d/ })).not.toHaveLength(0);
      }
    }
    claimsNothingMore();
  });

  it("says that the order is recorded when cases depend on it", async () => {
    expect(dependent.items.some((item) => item.order_dependent_cases > 0)).toBe(true);
    await renderPage(clustering, { group: { ...grouping, order_dependent_cases: 2 } });
    expect(screen.getByRole("link", { name: "2 cases" }).getAttribute("href")).toContain("order_dependent=true");
    expect((await screen.findAllByText("Recorded as")).length).toBe(3);
    claimsNothingMore();
  });
});

describe("the scope of a clustering", () => {
  const scope = (taking: number, rare: number, long: number, alone_: number): VariantClustering => ({
    ...(clustering as VariantClustering),
    min_cases: 2,
    max_steps: 1,
    scope: {
      taking_part: { variants: taking, cases: taking },
      too_rare: { variants: rare, cases: rare },
      too_long: { variants: long, cases: long },
      alone: { variants: alone_, cases: alone_ },
    },
  });
  const some = "those with at least 2 cases and at most 1 step";

  it.each([
    [0, 0, 0, 0, ["There is no variant to group"]],
    [2, 0, 0, 0, ["All 2 variants take part"]],
    [5, 0, 0, 0, ["All 5 variants take part"]],
    [2, 1, 0, 0, [`2 of 3 variants take part: ${some}`, "1 variant with 1 case is left out as rare: fewer than 2 cases"]],
    [2, 0, 2, 0, [`2 of 4 variants take part: ${some}`, "2 variants with 2 cases are left out as long: more than 1 step"]],
    [
      3,
      2,
      1,
      0,
      [
        `3 of 6 variants take part: ${some}`,
        "2 variants with 2 cases are left out as rare: fewer than 2 cases each",
        "1 variant with 1 case is left out as long: more than 1 step",
      ],
    ],
    [
      0,
      0,
      1,
      1,
      [
        "None of the 2 variants takes part",
        "1 variant with 1 case is left out as long: more than 1 step",
        "1 variant with 1 case is left alone, with nothing to be compared with",
      ],
    ],
    [0, 0, 0, 1, ["The only variant has nothing to be grouped with", "1 variant with 1 case is left alone, with nothing to be compared with"]],
    [0, 0, 1, 0, ["The only variant has nothing to be grouped with", "1 variant with 1 case is left out as long: more than 1 step"]],
  ])("writes %i taking part, %i rare, %i long and %i alone", (taking, rare, long, alone_, lines) => {
    render(<ClusterScope clustering={scope(taking, rare, long, alone_)} />);
    expect(screen.getAllByRole("listitem").map((item) => item.textContent)).toEqual(lines);
  });
});

describe("the way to similar variants", () => {
  it("is a link when the variants are grouped already", () => {
    render(<GroupSimilar groupingId="g" clusteringId="c" unknown={false} />);
    expect(href("Similar variants")).toBe("/variant-clusterings/c");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it.each([
    [{ id: "j", status: "pending", outcome_id: null }, "/variant-jobs/j"],
    [{ id: "j", status: "completed", outcome_id: "c" }, "/variant-clusterings/c"],
  ])("requests a grouping and follows %o", async (job, target) => {
    vi.mocked(callApi).mockResolvedValue(job);
    render(<GroupSimilar groupingId="g" clusteringId={null} unknown={false} />);
    await userEvent.click(screen.getByRole("button", { name: "Group similar variants" }));
    expect(callApi).toHaveBeenCalledWith("/api/v1/variant-groupings/g/clusterings", { method: "POST" });
    expect(push).toHaveBeenCalledWith(target);
  });

  it.each([
    [new ApiProblem(403, "Read only", undefined, "urn:pulse:problem:demo-read-only", "r"), "This demo shows prepared results only"],
    [new ApiProblem(409, "Grouping not supported", "Group again.", "about:blank", "r"), "Grouping not supported: Group again."],
    [new Error("offline"), "The request could not be sent."],
  ])("says why a request was not taken, and keeps the focus", async (problem, sentence) => {
    vi.mocked(callApi).mockRejectedValue(problem);
    render(<GroupSimilar groupingId="g" clusteringId={null} unknown={false} />);
    const button = screen.getByRole("button", { name: "Group similar variants" });
    await userEvent.click(button);
    expect((await screen.findByRole("alert")).textContent).toBe(sentence);
    expect(button.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
  });

  it("keeps the button beside a result of an earlier version", () => {
    render(<GroupSimilar groupingId="g" clusteringId={null} earlierId="old" unknown={false} />);
    expect(href("Similar variants from an earlier version")).toBe("/variant-clusterings/old");
    expect(screen.getByRole("button", { name: "Group similar variants" })).toBeTruthy();
  });

  it("says that it does not know when the list did not load", () => {
    render(<GroupSimilar groupingId="g" clusteringId={null} unknown />);
    expect(screen.getByText("Whether these variants are already grouped could not be loaded")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Group similar variants" })).toBeTruthy();
  });
});
