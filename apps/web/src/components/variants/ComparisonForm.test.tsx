import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiProblem, callApi } from "@/lib/client";
import activities from "@/test/variants/activities.json";
import job from "@/test/variants/comparison-job.json";
import list from "@/test/variants/comparison-list.json";

import { ComparisonForm } from "./ComparisonForm";
import { ComparisonList } from "./ComparisonList";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const names = activities.items.filter((item) => item.steps > 0).map((item) => item.activity);
const side = (name: "A" | "B") => within(screen.getByRole("group", { name }));
const form = () => render(<ComparisonForm groupingId="g" activities={names} activitiesFailed={false} />);
const compare = () => screen.getByRole("button", { name: "Compare" });

describe("the comparison form", () => {
  it("sends each side's conditions and follows the job to its result", async () => {
    const user = userEvent.setup();
    vi.mocked(callApi).mockResolvedValue(job);
    form();
    await user.type(side("A").getByLabelText("From"), "2026-03-02");
    side("B").getByLabelText("From").focus();
    await user.keyboard("2026-03-03");
    await user.click(side("B").getByText("Last step: any activity"));
    const last = within(side("B").getByRole("group", { name: "Last step" }));
    await user.click(last.getByRole("checkbox", { name: "Check" }));
    await user.click(compare());
    const [path, init] = vi.mocked(callApi).mock.calls[0]!;
    expect(path).toBe("/api/v1/variant-groupings/g/comparisons");
    expect(JSON.parse(String(init!.body))).toEqual({
      a: { period: { from: "2026-03-02T00:00:00Z", to: null } },
      b: { period: { from: "2026-03-03T00:00:00Z", to: null }, ends_with: ["Check"] },
    });
    // The recorded job has completed.
    expect(push).toHaveBeenCalledWith(`/variant-comparisons/${job.outcome_id}`);
  });

  it("opens the job while it is waiting", async () => {
    vi.mocked(callApi).mockResolvedValue({ ...job, status: "pending", outcome_id: null });
    form();
    await userEvent.click(compare());
    expect(push).toHaveBeenCalledWith(`/variant-jobs/${job.id}`);
  });

  it("puts an error at the control of its side and sends nothing", async () => {
    const user = userEvent.setup();
    form();
    const field = side("B").getByLabelText("To");
    await user.type(field, "tomorrow{Enter}");
    expect(field.getAttribute("aria-invalid")).toBe("true");
    expect(side("A").getByLabelText("To").getAttribute("aria-invalid")).toBeNull();
    expect(callApi).not.toHaveBeenCalled();
  });

  it.each<[string, Error, string]>([
    [
      "a refusal",
      new ApiProblem(422, "Invalid filter", "1 activity is unknown", "urn:pulse:problem:unknown-activity", "r"),
      "Invalid filter: 1 activity is unknown",
    ],
    ["a network error", new TypeError("fetch failed"), "The request could not be sent."],
  ])("says %s and can be sent again", async (_name, failure, words) => {
    vi.mocked(callApi).mockRejectedValue(failure);
    form();
    await userEvent.click(compare());
    expect((await screen.findByRole("alert")).textContent).toBe(words);
    expect(compare().hasAttribute("disabled")).toBe(false);
    expect(push).not.toHaveBeenCalled();
  });

  it("says a demo refuses, next to the button", async () => {
    vi.mocked(callApi).mockRejectedValue(
      new ApiProblem(403, "Read-only demo", undefined, "urn:pulse:problem:demo-read-only", "r"),
    );
    form();
    await userEvent.click(compare());
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toBe("This demo shows prepared results only");
    expect(compare().getAttribute("aria-describedby")).toBe(alert.id);
  });
});

describe("the stored comparisons", () => {
  it("writes each as a sentence that opens it", async () => {
    vi.mocked(callApi).mockResolvedValue(list);
    render(<ComparisonList groupingId="g" />);
    const link = await screen.findByRole("link");
    expect(link.getAttribute("href")).toBe(`/variant-comparisons/${list.items[0]!.id}`);
    // A midnight is its date alone, held to "UTC" by a space that does not break.
    expect(link.textContent).toBe(
      "Cases that started at or after 2026-03-02\u00a0UTC and before 2026-03-03\u00a0UTC, with last step Close, " +
        "against cases that started at or after 2026-03-03\u00a0UTC and before 2026-03-04\u00a0UTC, with last step Close",
    );
  });

  it("says when the list did not load", async () => {
    vi.mocked(callApi).mockRejectedValue(new ApiProblem(503, "Query timeout", undefined, "about:blank", "r"));
    render(<ComparisonList groupingId="g" />);
    expect((await screen.findByRole("alert")).textContent).toContain("The comparisons could not be loaded");
    expect(screen.queryByText("No comparisons")).toBeNull();
  });
});
