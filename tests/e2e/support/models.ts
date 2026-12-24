/**
 * Test data through the public API: import an event log, discover its model, remove it.
 * Interactions under test go through the browser; setting up a model does not need to.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { type APIRequestContext, expect } from "@playwright/test";

import { API_URL } from "../playwright.config";

export type Mapping = {
  case_id: string;
  activity: string;
  timestamp: string;
  lifecycle?: string;
  resource?: string;
};
const MAPPING: Mapping = { case_id: "case_id", activity: "activity", timestamp: "timestamp" };

async function poll<T extends { status: string }>(read: () => Promise<T>, timeoutMs: number): Promise<T> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const value = await read();
    if (value.status === "completed" || value.status === "failed") return value;
    if (Date.now() > deadline) throw new Error(`still ${value.status} after ${timeoutMs} ms`);
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
}

export async function importCsv(
  request: APIRequestContext,
  name: string,
  csv: string | Buffer,
  mapping: Mapping = MAPPING,
): Promise<string> {
  const response = await request.post(`${API_URL}/api/v1/ingestions`, {
    multipart: {
      options: JSON.stringify({ dataset_name: name, mapping }),
      file: { name: "events.csv", mimeType: "text/csv", buffer: Buffer.from(csv) },
    },
  });
  expect(response.status()).toBe(202);
  const id = ((await response.json()) as { id: string }).id;
  const job = await poll(
    async () =>
      (await (await request.get(`${API_URL}/api/v1/ingestions/${id}`)).json()) as {
        status: string;
        dataset_id: string | null;
      },
    120_000,
  );
  expect(job.status).toBe("completed");
  return job.dataset_id!;
}

export async function discover(request: APIRequestContext, datasetId: string, projection = "activity"): Promise<string> {
  const response = await request.post(`${API_URL}/api/v1/datasets/${datasetId}/discoveries`, {
    data: { projection },
  });
  expect([200, 202]).toContain(response.status());
  const id = ((await response.json()) as { id: string }).id;
  const job = await poll(
    async () =>
      (await (await request.get(`${API_URL}/api/v1/discoveries/${id}`)).json()) as {
        status: string;
        model_id: string | null;
      },
    300_000,
  );
  expect(job.status).toBe("completed");
  return job.model_id!;
}

/** Requests analytics for a model and waits for the result; returns its ID. */
export async function analyse(
  request: APIRequestContext,
  modelId: string,
  body: { end_activities?: string[]; start_activities?: string[]; resources?: string } = {},
): Promise<string> {
  const response = await request.post(`${API_URL}/api/v1/models/${modelId}/analytics`, { data: body });
  expect([200, 202]).toContain(response.status());
  const id = ((await response.json()) as { id: string }).id;
  const job = await poll(
    async () =>
      (await (await request.get(`${API_URL}/api/v1/analytics-jobs/${id}`)).json()) as {
        status: string;
        result_id: string | null;
      },
    300_000,
  );
  expect(job.status).toBe("completed");
  return job.result_id!;
}

/** Requests a dataset's variant grouping and waits for it; returns the job's and the grouping's IDs. */
export async function group(request: APIRequestContext, datasetId: string): Promise<{ jobId: string; groupingId: string }> {
  const response = await request.post(`${API_URL}/api/v1/datasets/${datasetId}/variants`);
  expect([200, 202]).toContain(response.status());
  const id = ((await response.json()) as { id: string }).id;
  const job = await poll(
    async () =>
      (await (await request.get(`${API_URL}/api/v1/variant-jobs/${id}`)).json()) as {
        status: string;
        outcome_id: string | null;
      },
    300_000,
  );
  expect(job.status).toBe("completed");
  return { jobId: id, groupingId: job.outcome_id! };
}

/**
 * Imports a reference model, or finds the stored one with the same content. `created` is true
 * only when this import stored it: a caller never deletes a model that was there before.
 */
export async function importModel(
  request: APIRequestContext,
  document: string | Buffer,
): Promise<{ id: string; created: boolean }> {
  const response = await request.post(`${API_URL}/api/v1/reference-models`, {
    headers: { "content-type": "application/json" },
    data: document.toString(),
  });
  expect([200, 201]).toContain(response.status());
  return { id: ((await response.json()) as { id: string }).id, created: response.status() === 201 };
}

/** Requests a conformance check and waits for it; returns the job's and the result's IDs. */
export async function checkConformance(
  request: APIRequestContext,
  datasetId: string,
  modelId: string,
): Promise<{ jobId: string; resultId: string }> {
  const response = await request.post(`${API_URL}/api/v1/datasets/${datasetId}/conformance`, {
    data: { model_id: modelId },
  });
  expect([200, 202]).toContain(response.status());
  const id = ((await response.json()) as { id: string }).id;
  const job = await poll(
    async () =>
      (await (await request.get(`${API_URL}/api/v1/conformance-jobs/${id}`)).json()) as {
        status: string;
        outcome_id: string | null;
      },
    300_000,
  );
  expect(job.status).toBe("completed");
  return { jobId: id, resultId: job.outcome_id! };
}

/** Deletes a model when nothing names it; one that a result or a job names stays. */
export async function removeModel(request: APIRequestContext, modelId: string): Promise<void> {
  const response = await request.delete(`${API_URL}/api/v1/reference-models/${modelId}`);
  expect([204, 404, 409]).toContain(response.status());
}

export async function removeDataset(request: APIRequestContext, datasetId: string): Promise<void> {
  const response = await request.delete(`${API_URL}/api/v1/datasets/${datasetId}`);
  expect([204, 404]).toContain(response.status());
}

/** A committed sample under datasets/synthetic, e.g. "itsm-small/events.csv". */
export function sample(file: string): Buffer {
  return readFileSync(path.resolve(__dirname, "../../../datasets/synthetic", file));
}

/**
 * A seeded random walk: `activities` activities, each followed by one of `successors`
 * neighbours. It shapes a graph of a chosen size for tests and benchmarks; it is not a
 * business process and never appears as one.
 */
export function walkLog(options: {
  activities: number;
  successors: number;
  cases: number;
  eventsPerCase: number;
  seed: number;
}): string {
  let state = options.seed >>> 0;
  const random = () => {
    // mulberry32
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const width = String(options.activities - 1).length;
  const name = (i: number) => `Step ${String(i).padStart(width, "0")}`;
  const start = Date.UTC(2026, 0, 5, 8, 0, 0);
  const lines = ["case_id,activity,timestamp"];
  for (let c = 0; c < options.cases; c++) {
    let step = Math.floor(random() * options.activities);
    const caseId = `W-${String(c).padStart(6, "0")}`;
    for (let e = 0; e < options.eventsPerCase; e++) {
      const at = new Date(start + (c * options.eventsPerCase + e) * 60_000).toISOString();
      lines.push(`${caseId},${name(step)},${at}`);
      step = (step + 1 + Math.floor(random() * options.successors)) % options.activities;
    }
  }
  return `${lines.join("\n")}\n`;
}

/**
 * A seeded staged log: `layers` stages of `perLayer` alternative activities. Each case
 * starts in the first stage and moves to one of `successors` activities of the next stage,
 * or with probability `rework` back to the previous stage, until it passes the last one.
 * The shape of a process model (few ranks, many alternatives, some rework), of a chosen
 * size; it is test input, never presented as a business process.
 */
export function stagedLog(options: {
  layers: number;
  perLayer: number;
  successors: number;
  rework: number;
  cases: number;
  seed: number;
}): string {
  let state = options.seed >>> 0;
  const random = () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const pad = (n: number, of: number) => String(n).padStart(String(of - 1).length, "0");
  const name = (layer: number, j: number) => `Stage ${pad(layer, options.layers)} task ${pad(j, options.perLayer)}`;
  const start = Date.UTC(2026, 0, 5, 8, 0, 0);
  const lines = ["case_id,activity,timestamp"];
  let minute = 0;
  for (let c = 0; c < options.cases; c++) {
    const caseId = `S-${String(c).padStart(6, "0")}`;
    let layer = 0;
    let j = Math.floor(random() * options.perLayer);
    for (let step = 0; step < options.layers * 3 && layer < options.layers; step++) {
      lines.push(`${caseId},${name(layer, j)},${new Date(start + minute++ * 60_000).toISOString()}`);
      const back = layer > 0 && random() < options.rework;
      layer += back ? -1 : 1;
      // Rework returns to the same task position one stage back.
      if (!back) j = (j + Math.floor(random() * options.successors)) % options.perLayer;
    }
  }
  return `${lines.join("\n")}\n`;
}
