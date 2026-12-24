import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { WHAT_A_VERDICT_SAYS } from "@/lib/conformance";
import limited from "@/test/conformance/result-limited.json";
import result from "@/test/conformance/result.json";

import ResultPage from "./page";

const notFound = vi.fn(() => {
  throw new Error("not found");
});
vi.mock("next/navigation", () => ({ notFound: () => notFound() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.mocked(apiGet).mockReset();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });

async function renderPage(found: unknown, dataset: unknown = ok({ name: "Noisy ITSM", version: 1 })) {
  vi.mocked(apiGet).mockImplementation((async (path: string) =>
    path.includes("/datasets/") ? dataset : found) as typeof apiGet);
  render(await ResultPage({ params: Promise.resolve({ id: "r" }) }));
}

const region = (name: string) => screen.getByRole("region", { name });
const plain = (element: Element) => element.textContent!.replace(/\s+/g, " ").trim();
const hrefs = (element: HTMLElement) =>
  within(element)
    .queryAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);

const base = `/conformance/${result.id}`;

describe("the result page", () => {
  it("asks the question as a sentence with both names linked", async () => {
    await renderPage(ok(result));
    const heading = screen.getByRole("heading", { level: 1 });
    expect(plain(heading)).toBe("Noisy ITSM v1 checked against Incident management");
    expect(hrefs(heading)).toEqual([
      ["Noisy ITSM v1", `/datasets/${result.dataset_id}`],
      ["Incident management", `/reference-models/${result.model.id}`],
    ]);
    expect(screen.queryByText(/earlier version/)).toBeNull();
  });

  it("gives the three verdicts with every denominator, zero counts included", async () => {
    await renderPage(ok(result));
    const verdicts = region("Verdicts");
    expect(plain(verdicts.querySelector("p")!)).toBe(
      "Of 100 cases, 100 have a completed activity and 0 have none. Of those 100: 53 conform. " +
        "27 deviate: 6 may be incomplete, 21 cannot be completed. 20 are undetermined: " +
        "20 because an order is not recorded, 0 because a limit was reached.",
    );
    expect(plain(verdicts)).toContain(WHAT_A_VERDICT_SAYS);
    expect(hrefs(verdicts).map(([, href]) => href)).toEqual([
      `${base}/cases`,
      `${base}/cases`,
      `${base}/cases?verdict=without_steps`,
      `${base}/cases`,
      `${base}/cases?verdict=conforming`,
      `${base}/cases?verdict=deviating`,
      `${base}/cases?verdict=deviating&may_be_incomplete=true`,
      `${base}/cases?verdict=deviating&may_be_incomplete=false`,
      `${base}/cases?verdict=undetermined`,
      `${base}/cases?verdict=undetermined&reason=order`,
      `${base}/cases?verdict=undetermined&reason=limit`,
    ]);
  });

  it("states the rate over the decided cases and the range as two statements", async () => {
    await renderPage(ok(result));
    const lines = [...region("Fitness").querySelectorAll("p")].map(plain);
    expect(lines).toEqual([
      "Case fitness: 53 of 80 decided cases conform.",
      "Counting the 20 undetermined cases either way, between 53 and 73 of the 100 cases with a completed activity conform.",
      "Alignment fitness: 32 changes of at most 851 over the same 80 cases.",
    ]);
  });

  it("says nothing of what is not assessed or of limits where there is nothing to say", async () => {
    await renderPage(ok(result));
    expect(screen.queryByRole("region", { name: "What is not assessed" })).toBeNull();
    expect(screen.queryByRole("region", { name: "Limits that were reached" })).toBeNull();
  });

  it("says each budget by scope, with its forms and cases linked", async () => {
    await renderPage(ok(limited));
    const limits = region("Limits that were reached");
    const id = `/conformance/${limited.id}`;
    expect(within(limits).getAllByRole("listitem").map(plain)).toEqual([
      "4 forms, with 9 cases, were not checked: the check of each needs more than the limit of 6 pairs.",
      "7 forms, with 7 cases, were not checked: the limit for all checks of this result (40 pairs) was used up before them.",
      "6 deviating forms, with 6 cases, have no listed deviations: the limit for all explanations of this result (600) was used up before them.",
    ]);
    expect(hrefs(limits).map(([, href]) => href)).toEqual([
      `${id}?reason=limit&limit_scope=form#forms`,
      `${id}/cases?reason=limit&limit_scope=form`,
      `${id}?reason=limit&limit_scope=result#forms`,
      `${id}/cases?reason=limit&limit_scope=result`,
      `${id}?not_listed=result#forms`,
      `${id}/cases?not_listed=result`,
    ]);
  });

  it("says which deviating cases alignment fitness leaves out", async () => {
    await renderPage(ok(limited));
    const fitness = region("Fitness");
    expect(plain(fitness)).toContain(
      "Alignment fitness: 19 changes of at most 717 over 68 cases." +
        "6 deviating cases are not counted: their deviations are not listed.",
    );
    expect(within(fitness).getByRole("link", { name: "6 deviating cases that are not counted" }).getAttribute("href")).toBe(
      `/conformance/${limited.id}/cases?not_listed=result`,
    );
  });

  it("marks a result of an earlier version", async () => {
    await renderPage(ok({ ...result, current: false }));
    expect(screen.getByText(/from an earlier version of this code/)).toBeTruthy();
  });

  it("shows a message while the API is unavailable, and is not found for a deleted dataset", async () => {
    await renderPage({ kind: "unreachable" });
    expect(screen.getByText("The result cannot be shown while the API is unavailable")).toBeTruthy();
    cleanup();
    await expect(renderPage(ok(result), { kind: "not_found" })).rejects.toThrow("not found");
    await expect(renderPage({ kind: "not_found" })).rejects.toThrow("not found");
  });
});
