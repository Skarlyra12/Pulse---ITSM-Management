import { act, cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { VariantJob } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import comparisonJob from "@/test/variants/comparison-job.json";
import completed from "@/test/variants/job-completed.json";
import failed from "@/test/variants/job-failed.json";
import pending from "@/test/variants/job-pending.json";

import { RequestVariants } from "../../app/datasets/[id]/RequestVariants";
import { VariantProgress } from "./VariantProgress";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.resetAllMocks();
});

const job = (value: unknown) => value as VariantJob;
const gone = new ApiProblem(404, "Variant job not found", undefined, "urn:pulse:problem:variant-job-not-found", "r");

describe("the job page", () => {
  it("waits, then links to the grouping", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockResolvedValue(completed);
    render(<VariantProgress initial={job(pending)} />);
    expect(screen.getByText("Waiting for a worker")).toBeTruthy();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/variants/${completed.outcome_id}`,
    );
  });

  it("says what is running", () => {
    render(<VariantProgress initial={job({ ...pending, status: "running" })} />);
    expect(screen.getByText("Grouping cases")).toBeTruthy();
  });

  it("links to the result of a comparison and back to its grouping", () => {
    render(<VariantProgress initial={job(comparisonJob)} />);
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/variant-comparisons/${comparisonJob.outcome_id}`,
    );
    expect(screen.getByRole("link", { name: "Back to the variants" })).toBeTruthy();
  });

  it("links to the result of a clustering", () => {
    render(<VariantProgress initial={job({ ...comparisonJob, kind: "clustering", input: null })} />);
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/variant-clusterings/${comparisonJob.outcome_id}`,
    );
  });

  it("shows why a job failed, with the limit", () => {
    render(<VariantProgress initial={job(failed)} />);
    expect(screen.getByRole("alert").textContent).toContain("23 events exceed the limit of 5");
    expect(screen.queryByRole("link", { name: "Open the result" })).toBeNull();
  });

  it("says when the job is gone with its dataset", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockRejectedValue(gone);
    render(<VariantProgress initial={job(pending)} />);
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("alert").textContent).toContain("its dataset was deleted");
  });
});

describe("Find variants", () => {
  const find = () => userEvent.click(screen.getByRole("button", { name: "Find variants" }));

  it("opens the job, or the grouping that exists already", async () => {
    vi.mocked(callApi).mockResolvedValueOnce(pending).mockResolvedValueOnce(completed);
    render(<RequestVariants datasetId="d" />);
    await find();
    expect(push).toHaveBeenLastCalledWith(`/variant-jobs/${pending.id}`);
    cleanup();
    render(<RequestVariants datasetId="d" />);
    await find();
    expect(push).toHaveBeenLastCalledWith(`/variants/${completed.outcome_id}`);
  });

  it.each([
    [
      new ApiProblem(403, "Read-only demo", "This is a read-only demo", "urn:pulse:problem:demo-read-only", "r"),
      "This demo shows prepared results only",
    ],
    [
      new ApiProblem(422, "Dataset exceeds the variants limit", "The limit is 5.", "urn:pulse:problem:dataset-too-large", "r"),
      "Dataset exceeds the variants limit: The limit is 5.",
    ],
  ])("says next to the button why the request was refused %#", async (refusal, message) => {
    vi.mocked(callApi).mockRejectedValue(refusal);
    render(<RequestVariants datasetId="d" />);
    await find();
    expect(screen.getByRole("alert").textContent).toBe(message);
    expect(screen.getByRole("button", { name: "Find variants" }).getAttribute("aria-describedby")).toBe("variants-error");
  });
});
