/** The dataset section and its wiring, the model pages and the job page, with the recorded answers. */
import { act, cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import ReferenceModelPage from "@/app/reference-models/[id]/page";
import ReferenceModelsPage from "@/app/reference-models/page";
import DatasetPage from "@/app/datasets/[id]/page";
import { RequestConformance } from "@/app/datasets/[id]/RequestConformance";
import ConformanceJobPage from "@/app/conformance-jobs/[id]/page";
import { apiGet, type ConformanceJob, type ReferenceModel } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import refusedByJob from "@/test/conformance/delete-refused-live-job.json";
import refusedByResult from "@/test/conformance/delete-refused-result.json";
import completed from "@/test/conformance/job-completed.json";
import liveJob from "@/test/conformance/model-with-live-job.json";
import withResult from "@/test/conformance/model-with-result.json";
import failed from "@/test/conformance/job-failed.json";
import modelNotFound from "@/test/conformance/job-failed-model-not-found.json";
import running from "@/test/conformance/job-running.json";
import demoCheck from "@/test/conformance/refused-demo-check.json";
import overLimit from "@/test/conformance/refused-dataset-too-large.json";
import olderResults from "@/test/conformance/results-of-dataset-not-current.json";
import pending from "@/test/conformance/job-pending.json";
import allModels from "@/test/conformance/model-list-all.json";
import models from "@/test/conformance/model-list.json";
import model from "@/test/conformance/model.json";
import results from "@/test/conformance/results-of-dataset.json";
import ofModel from "@/test/conformance/results-of-model.json";
import emptyBlock from "@/test/conformance/refused-empty-block.json";

import { ConformanceProgress } from "./ConformanceProgress";
import { ConformanceSection } from "./ConformanceSection";
import { DeleteModel } from "./DeleteModel";
import { ImportModel } from "./ImportModel";

const push = vi.fn();
const refresh = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, refresh }),
  notFound: () => {
    throw new Error("not found");
  },
}));
vi.mock("@/lib/api", () => ({
  apiGet: vi.fn(),
  getPresentation: async () => ({ resource_names: "recorded" }),
}));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });
const job = (value: unknown) => value as ConformanceJob;
/** A recorded problem, as the client throws it. */
const problem = (body: typeof demoCheck) =>
  new ApiProblem(body.status, body.title, body.detail, body.type, body.request_id);
const demo = problem(demoCheck);
// The platform's own 503 and 404 shapes are constructed here, as in the variant pages' tests.
const DEMO = "This demo shows prepared results only";
const down = new ApiProblem(503, "Query timeout", undefined, "about:blank", "r");

describe("the section Conformance of a dataset", () => {
  const show = (list: { items: unknown[]; next_cursor: string | null } | null) =>
    render(
      <ConformanceSection results={list as never}>
        <p>control</p>
      </ConformanceSection>,
    );

  it("lists each stored result with its model and verdicts", () => {
    show(results);
    const first = results.items[0]!;
    const link = screen.getByRole("link", { name: "Incident management" });
    expect(link.getAttribute("href")).toBe(`/conformance/${first.id}`);
    expect(
      screen.getByText(
        "53 conforming, 21 deviating (3 may be incomplete, 18 cannot be completed), " +
          "26 undetermined (10 order not recorded, 16 not checked) of 100 cases with a completed activity",
      ),
    ).toBeTruthy();
    expect(screen.getByText("The newest 100 are listed")).toBeTruthy();
  });

  it("marks the result of an older version beside a current one", () => {
    show(olderResults);
    const rows = screen.getAllByRole("row").slice(1);
    expect(rows.map((row) => row.textContent!.includes("(older version)"))).toEqual([false, true]);
  });

  it("says that none is stored only when the list loaded empty", () => {
    show({ items: [], next_cursor: null } as never);
    expect(screen.getByText("No check yet")).toBeTruthy();
    cleanup();
    show(null);
    expect(screen.getByText("Checks cannot be listed while the API is unavailable")).toBeTruthy();
    expect(screen.queryByText("No check yet")).toBeNull();
  });
});

describe("the dataset page", () => {
  it("asks for this dataset's checks and for the models, and passes both to the section", async () => {
    const dataset = {
      id: "d",
      name: "Sample",
      version: 1,
      event_count: 23,
      case_count: 9,
      activity_count: 3,
      source: { filename: "e.csv", format: "csv", bytes: 1, sha256: "a".repeat(64) },
    };
    // Each address is answered exactly: a wrong one is left unreachable.
    const answers: Record<string, unknown> = {
      "/api/v1/datasets/d": dataset,
      "/api/v1/datasets/d/models": [],
      "/api/v1/datasets/d/variants?limit=100": { items: [], next_cursor: null },
      "/api/v1/datasets/d/conformance?limit=100": results,
      "/api/v1/reference-models?limit=100": allModels,
    };
    vi.mocked(apiGet).mockImplementation((async (path: string) =>
      path in answers ? ok(answers[path]) : { kind: "unreachable" }) as typeof apiGet);
    vi.mocked(callApi).mockResolvedValue({ items: [], next_cursor: null });
    render(await DatasetPage({ params: Promise.resolve({ id: "d" }), searchParams: Promise.resolve({}) }));
    const section = within(screen.getByRole("region", { name: "Conformance" }));
    expect(section.getByRole("link", { name: "Incident management" }).getAttribute("href")).toBe(
      `/conformance/${results.items[0]!.id}`,
    );
    const choice = section.getByRole("combobox", { name: "Reference model" });
    expect(within(choice).getAllByRole("option").map((option) => option.textContent)).toEqual(
      allModels.items.map((item) => item.name),
    );
  });
});

describe("requesting a check", () => {
  const press = () => userEvent.click(screen.getByRole("button", { name: "Check against this model" }));
  const page = () => <RequestConformance datasetId="d" models={allModels} />;

  it("sends the chosen model, and opens the job or the stored result", async () => {
    vi.mocked(callApi).mockResolvedValueOnce(pending).mockResolvedValueOnce(completed);
    render(page());
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Reference model" }), "Incident management");
    await press();
    expect(vi.mocked(callApi).mock.calls[0]).toEqual([
      "/api/v1/datasets/d/conformance",
      expect.objectContaining({ body: JSON.stringify({ model_id: model.id }) }),
    ]);
    expect(push).toHaveBeenLastCalledWith(`/conformance-jobs/${pending.id}`);
    cleanup();
    render(page());
    await press();
    expect(push).toHaveBeenLastCalledWith(`/conformance/${completed.outcome_id}`);
  });

  it.each([
    [demo, DEMO],
    [problem(overLimit), "Dataset exceeds the conformance limit: The dataset has 24 events; the limit is 1."],
  ])("says next to the button why the request was refused %#", async (refusal, message) => {
    vi.mocked(callApi).mockRejectedValue(refusal);
    render(page());
    await press();
    expect(screen.getByRole("alert").textContent).toBe(message);
  });

  it("asks for more models only when told to", async () => {
    vi.mocked(callApi).mockResolvedValue({ items: [allModels.items[2]], next_cursor: null });
    render(<RequestConformance datasetId="d" models={models} />);
    expect(callApi).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Load more models" }));
    expect(screen.getByRole("option", { name: "Incident management" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Load more models" })).toBeNull();
    expect(document.activeElement).toBe(screen.getByRole("combobox", { name: "Reference model" }));
  });

  it("takes one press while a page of models is loading", async () => {
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(<RequestConformance datasetId="d" models={models} />);
    const button = screen.getByRole("button", { name: "Load more models" });
    await userEvent.dblClick(button);
    expect(button.getAttribute("aria-disabled")).toBe("true");
    expect(callApi).toHaveBeenCalledTimes(1);
  });

  it("asks for a model first, and never when the list did not load", () => {
    render(<RequestConformance datasetId="d" models={{ items: [], next_cursor: null }} />);
    expect(screen.getByRole("link", { name: "Import a reference model first" }).getAttribute("href")).toBe(
      "/reference-models",
    );
    cleanup();
    render(<RequestConformance datasetId="d" models={null} />);
    expect(screen.getByText("Reference models cannot be listed while the API is unavailable")).toBeTruthy();
    expect(screen.queryByText("Import a reference model first")).toBeNull();
  });
});

describe("the list of reference models", () => {
  it("shows each model with its counts, linked", async () => {
    vi.mocked(callApi).mockResolvedValue(allModels);
    render(<ReferenceModelsPage />);
    const row = await screen.findByRole("row", { name: /Incident management/ });
    expect(within(row).getByRole("link").getAttribute("href")).toBe(`/reference-models/${model.id}`);
    expect(within(row).getAllByRole("cell").slice(0, 3).map((cell) => cell.textContent)).toEqual(["8", "15", "9"]);
    expect(screen.getByRole("button", { name: "Import model" })).toBeTruthy();
  });

  it("says that it is loading", () => {
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(<ReferenceModelsPage />);
    expect(screen.getByText("Loading")).toBeTruthy();
    expect(screen.queryByText("No reference models")).toBeNull();
  });

  it("says when there is none, and when the list did not load", async () => {
    vi.mocked(callApi).mockResolvedValue({ items: [], next_cursor: null });
    render(<ReferenceModelsPage />);
    expect(await screen.findByText("No reference models")).toBeTruthy();
    cleanup();
    vi.mocked(callApi).mockRejectedValue(down);
    render(<ReferenceModelsPage />);
    expect(await screen.findByText("The reference models could not be loaded: Query timeout")).toBeTruthy();
    expect(screen.queryByText("No reference models")).toBeNull();
  });
});

describe("importing a model", () => {
  const submit = () => userEvent.click(screen.getByRole("button", { name: "Import model" }));
  const answer = (body: unknown, status: number) =>
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status })));

  it("fills the text area from a file and opens the stored model", async () => {
    answer(model, 200);
    render(<ImportModel />);
    await userEvent.upload(screen.getByLabelText("Fill from a file"), new File(['{"a":1}'], "m.json"));
    expect((screen.getByLabelText("Model document") as HTMLTextAreaElement).value).toBe('{"a":1}');
    await submit();
    expect(push).toHaveBeenCalledWith(`/reference-models/${model.id}`);
  });

  it("does not read a file that is not UTF-8", async () => {
    render(<ImportModel />);
    // 0xE9 alone is "é" in Latin-1 and no character in UTF-8.
    const latin1 = new File([new Uint8Array([0x22, 0xe9, 0x22])], "m.json");
    await userEvent.upload(screen.getByLabelText("Fill from a file"), latin1);
    expect((await screen.findByRole("alert")).textContent).toBe("The file could not be read.");
    expect((screen.getByLabelText("Model document") as HTMLTextAreaElement).value).toBe("");
  });

  it("says a refusal at the form and keeps the document", async () => {
    answer(emptyBlock, 422);
    render(<ImportModel />);
    const area = screen.getByLabelText("Model document");
    await userEvent.type(area, "text");
    await submit();
    expect(screen.getByRole("alert").textContent).toBe("The block at /model/sequence/1 has no part.");
    expect(area.getAttribute("aria-invalid")).toBe("true");
    expect((area as HTMLTextAreaElement).value).toBe("text");
    expect(push).not.toHaveBeenCalled();
  });
});

describe("one model", () => {
  const renderModel = async (found: unknown) => {
    vi.mocked(apiGet).mockResolvedValue(found as never);
    vi.mocked(callApi).mockResolvedValue(ofModel);
    render(await ReferenceModelPage({ params: Promise.resolve({ id: model.id }) }));
  };

  it("states its counts and checksum and outlines it in words", async () => {
    await renderModel(ok(model));
    expect(screen.getByText("8 activities, 15 blocks, 9 states; the shortest run has 5 steps")).toBeTruthy();
    expect(screen.getByText(`checksum ${model.checksum}`)).toBeTruthy();
    const outline = screen.getByRole("list", { name: "Outline of the model" });
    expect(within(outline).getAllByText("in sequence")).toHaveLength(2);
    expect(within(outline).getAllByText("optional")).toHaveLength(3);
    expect(within(outline).getByText("one or more times")).toBeTruthy();
    expect(within(outline).getAllByText("Resolve")).toHaveLength(2);
    expect(outline.querySelector("svg, canvas")).toBeNull();
  });

  it("lists the results that use it", async () => {
    await renderModel(ok(model));
    const list = await screen.findByRole("list", { name: "Results that use this model" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(list.textContent).toContain(
      "53 conforming, 27 deviating (6 may be incomplete, 21 cannot be completed), " +
        "20 undetermined (20 order not recorded, 0 not checked) of 100 cases",
    );
    expect(within(list).getAllByRole("link").map((link) => link.getAttribute("href"))).toEqual(
      ofModel.items.flatMap((item) => [`/conformance/${item.id}`, `/datasets/${item.dataset_id}`]),
    );
    expect(list.textContent).not.toContain("(older version)");
  });

  it("marks a result of an older version, and says while the results load", async () => {
    vi.mocked(apiGet).mockResolvedValue(ok(model) as never);
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(await ReferenceModelPage({ params: Promise.resolve({ id: model.id }) }));
    expect(screen.getByText("Loading")).toBeTruthy();
    expect(screen.queryByText("No results")).toBeNull();
    cleanup();
    // Recorded for a dataset's list; the items of a model's list have the same members.
    vi.mocked(callApi).mockResolvedValue(olderResults);
    render(await ReferenceModelPage({ params: Promise.resolve({ id: model.id }) }));
    const list = await screen.findByRole("list", { name: "Results that use this model" });
    expect(within(list).getAllByRole("listitem").map((item) => item.textContent!.includes("(older version)"))).toEqual([
      false,
      true,
    ]);
  });

  it("shows a message while the API is unavailable, and is not found when gone", async () => {
    await renderModel({ kind: "unreachable" });
    expect(screen.getByText("The model cannot be shown while the API is unavailable")).toBeTruthy();
    cleanup();
    await expect(renderModel({ kind: "not_found" })).rejects.toThrow("not found");
  });
});

describe("deleting a model", () => {
  const show = () => render(<DeleteModel model={model as ReferenceModel} />);
  const confirm = async () => {
    await userEvent.click(screen.getByRole("button", { name: "Delete model" }));
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
  };

  it("moves focus to the button that takes the place of the pressed one", async () => {
    show();
    await userEvent.click(screen.getByRole("button", { name: "Delete model" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Keep model" }));
    await userEvent.click(screen.getByRole("button", { name: "Keep model" }));
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "Delete model" }));
  });

  it("asks first, then returns to the list", async () => {
    show();
    await confirm();
    expect(callApi).toHaveBeenCalledWith(`/api/v1/reference-models/${model.id}`, { method: "DELETE" });
    expect(push).toHaveBeenCalledWith("/reference-models");
  });

  it("says why the demo keeps it", async () => {
    vi.mocked(callApi).mockRejectedValue(demo);
    show();
    await confirm();
    expect(screen.getByRole("alert").textContent).toBe(DEMO);
  });

  it.each([refusedByResult, refusedByJob])(
    "says why, and reads the page again, when something has named the model since %#",
    async (body) => {
      vi.mocked(callApi).mockRejectedValue(new ApiProblem(409, body.title, body.detail, body.type, "r"));
      show();
      await confirm();
      expect(screen.getByRole("alert").textContent).toBe(`${body.title}: ${body.detail}`);
      expect(refresh).toHaveBeenCalled();
    },
  );

  it.each([
    [
      withResult,
      "This model has 1 result. A result leaves only with its dataset, so the model cannot be deleted before them.",
    ],
    [liveJob, "A check against this model is waiting or running, so the model cannot be deleted yet."],
  ])("has no button while something names it %#", (named, sentence) => {
    render(<DeleteModel model={named as ReferenceModel} />);
    expect(screen.getByText(sentence)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });
});

describe("the job page", () => {
  it("waits, then links to the result", async () => {
    vi.useFakeTimers();
    vi.mocked(callApi).mockResolvedValue(completed);
    render(<ConformanceProgress initial={job(pending)} />);
    expect(screen.getByText("Waiting for a worker")).toBeTruthy();
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("link", { name: "Open the result" }).getAttribute("href")).toBe(
      `/conformance/${completed.outcome_id}`,
    );
  });

  it("links to the model of the check and states the time of each stage", () => {
    render(<ConformanceProgress initial={job(completed)} />);
    expect(screen.getByRole("link", { name: "The model of this check" }).getAttribute("href")).toBe(
      `/reference-models/${completed.model_id}`,
    );
    expect(
      screen.getByText(
        "read 1 ms · built the model 1 ms · grouped 1 ms · checked 1 ms · explained 1 ms · " +
          "verified 1 ms · serialized 1 ms · stored 1 ms",
      ),
    ).toBeTruthy();
  });

  it("links a failed job to its model only when the model is found", async () => {
    vi.mocked(callApi).mockResolvedValue(model);
    render(<ConformanceProgress initial={job(failed)} />);
    expect(await screen.findByRole("link", { name: "The model of this check" })).toBeTruthy();
    expect(callApi).toHaveBeenCalledWith(`/api/v1/reference-models/${failed.model_id}`);
    expect(screen.queryByText("The model of this check no longer exists")).toBeNull();
  });

  it("says that the model of a failed job is gone, whatever the job failed of", async () => {
    vi.mocked(callApi).mockRejectedValue(
      new ApiProblem(404, "Reference model not found", undefined, "urn:pulse:problem:reference-model-not-found", "r"),
    );
    render(<ConformanceProgress initial={job(failed)} />);
    expect(await screen.findByText("The model of this check no longer exists")).toBeTruthy();
    expect(screen.getByRole("alert").textContent).toContain(failed.error.detail);
    expect(screen.queryByRole("link", { name: "The model of this check" })).toBeNull();
  });

  it("says nothing of a failed job's model when it cannot be asked for", async () => {
    vi.mocked(callApi).mockRejectedValue(down);
    render(<ConformanceProgress initial={job(failed)} />);
    await act(async () => {});
    expect(callApi).toHaveBeenCalledWith(`/api/v1/reference-models/${failed.model_id}`);
    expect(screen.queryByRole("link", { name: "The model of this check" })).toBeNull();
    expect(screen.queryByText("The model of this check no longer exists")).toBeNull();
  });

  it("says what is running", () => {
    render(<ConformanceProgress initial={job(running)} />);
    expect(screen.getByText("Checking")).toBeTruthy();
    expect(screen.queryByText(/ ms/)).toBeNull();
  });

  it("shows why a job failed", () => {
    render(<ConformanceProgress initial={job(failed)} />);
    expect(screen.getByRole("alert").textContent).toContain(failed.error.detail);
    expect(screen.queryByRole("link", { name: "Open the result" })).toBeNull();
  });

  it("says that the model no longer exists, and that the dataset was deleted", async () => {
    render(<ConformanceProgress initial={job(modelNotFound)} />);
    expect(screen.getByRole("alert").textContent).toContain("The model of this check no longer exists");
    expect(screen.queryByRole("link", { name: "The model of this check" })).toBeNull();
    cleanup();
    vi.useFakeTimers();
    vi.mocked(callApi).mockRejectedValue(
      new ApiProblem(404, "Conformance job not found", undefined, "urn:pulse:problem:conformance-job-not-found", "r"),
    );
    render(<ConformanceProgress initial={job(pending)} />);
    await act(() => vi.advanceTimersByTimeAsync(1000));
    expect(screen.getByRole("alert").textContent).toContain("its dataset was deleted");
  });

  it("says so while the API is unavailable", async () => {
    vi.mocked(apiGet).mockResolvedValue({ kind: "unreachable" });
    render(await ConformanceJobPage({ params: Promise.resolve({ id: "j" }) }));
    expect(screen.getByText("The job cannot be shown while the API is unavailable")).toBeTruthy();
  });
});
