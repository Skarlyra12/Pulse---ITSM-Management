/**
 * Rendering benchmark of the process explorer (ADR-0025): what a view costs from the API to
 * the first painted frame, and how the page answers afterwards.
 *
 * Tiers (activities / transitions): the committed ITSM sample (8/12), seeded staged logs of
 * 100/~500, 300/~1,350 (the default budget) and 500/~2,000 (ten stages of alternatives,
 * with rework), and the
 * 2,000/~80,000 high-cardinality stress walk. For each tier:
 *
 * - the endpoint, from Node: median and slowest of 6 warm requests, payload bytes raw and
 *   gzipped, and the status (200, or 422 when the view is over budget);
 * - in Chromium at 1440x900, on the production build: fetch, layout (worker round trip) and
 *   render (commit to the first painted frame) from the page's own performance marks;
 *   long tasks on the main thread until then; peak used JS heap of the page (the layout
 *   worker's heap is not included); the latency of selecting an activity (click to the
 *   frame after the inspector shows it); frame intervals during scripted zoom and pan.
 *
 * With PULSE_BENCH_MEASURE=time (Phase 04), each tier also gets an analytics result and the
 * explorer opens under the time measure: the record adds the overlay endpoint (latency,
 * payload) and when the times were on screen (`timing_ms`), against the same marks.
 *
 * Run against the production build (`make up`), never `next dev`. The view budget is the
 * API's setting: run once with the defaults and once with raised budgets
 * (PULSE_GRAPH_VIEW_MAX_ACTIVITIES=5000 PULSE_GRAPH_VIEW_MAX_TRANSITIONS=100000) to measure
 * what the defaults refuse. Results are appended to PULSE_BENCH_OUT (JSON lines).
 *
 *   npx -w @pulse/e2e playwright test -c playwright.bench.config.ts
 */
import { appendFileSync } from "node:fs";
import os from "node:os";
import { gzipSync } from "node:zlib";

import { type APIRequestContext, expect, type Page, test } from "@playwright/test";

import { API_URL } from "../playwright.config";
import { analyse, discover, importCsv, sample, stagedLog, walkLog } from "../support/models";

type Tier = { name: string; source: () => string | Buffer };

const TIERS: Tier[] = [
  { name: "itsm-8x12", source: () => sample("itsm-small/events.csv") },
  {
    name: "staged-100x500",
    source: () => stagedLog({ layers: 10, perLayer: 10, successors: 5, rework: 0.08, cases: 3_000, seed: 101 }),
  },
  {
    // At the default budget (300 activities, 1,500 transitions).
    name: "staged-300x1350",
    source: () => stagedLog({ layers: 10, perLayer: 30, successors: 4, rework: 0.08, cases: 8_000, seed: 303 }),
  },
  {
    name: "staged-500x2000",
    source: () => stagedLog({ layers: 10, perLayer: 50, successors: 4, rework: 0.08, cases: 12_000, seed: 202 }),
  },
  {
    name: "stress-2000x80000",
    source: () => walkLog({ activities: 2_000, successors: 40, cases: 100_000, eventsPerCase: 10, seed: 303 }),
  },
];
const RENDER_TIMEOUT_MS = 120_000;
const OUT = process.env.PULSE_BENCH_OUT;
const MEASURE = process.env.PULSE_BENCH_MEASURE === "time" ? "time" : "frequency";

test.describe.configure({ mode: "serial" });

/** One dataset per tier, kept between runs: the second run (other budgets) reuses it. */
async function modelFor(request: APIRequestContext, tier: Tier): Promise<string> {
  const name = `bench-render-${tier.name}`;
  const datasets = (await (await request.get(`${API_URL}/api/v1/datasets`)).json()) as {
    id: string;
    name: string;
  }[];
  const existing = datasets.find((d) => d.name === name);
  const datasetId = existing?.id ?? (await importCsv(request, name, tier.source()));
  return discover(request, datasetId);
}

async function endpoint(request: APIRequestContext, modelId: string) {
  const url = `${API_URL}/api/v1/models/${modelId}/graph`;
  await request.get(url); // warm-up
  const times: number[] = [];
  let body: Buffer = Buffer.alloc(0);
  let status = 0;
  for (let i = 0; i < 6; i++) {
    const started = performance.now();
    const response = await request.get(url);
    body = await response.body();
    times.push(performance.now() - started);
    status = response.status();
  }
  times.sort((a, b) => a - b);
  const json = JSON.parse(body.toString()) as Record<string, unknown>;
  return {
    status,
    median_ms: round((times[2]! + times[3]!) / 2),
    slowest_ms: round(times.at(-1)!),
    payload_bytes: body.length,
    payload_gzip_bytes: gzipSync(body).length,
    budget: json.budget ?? { max_activities: json.max_activities, max_transitions: json.max_transitions },
    counts: json.counts ?? { visible_activities: json.visible_activities, visible_transitions: json.visible_transitions },
  };
}

const round = (n: number) => Math.round(n * 10) / 10;

async function instrument(page: Page) {
  await page.addInitScript(() => {
    const bench = { longTasks: [] as [number, number][], heap: 0, frames: [] as number[], recording: false };
    (window as unknown as { __bench: typeof bench }).__bench = bench;
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) bench.longTasks.push([e.startTime, e.duration]);
    }).observe({ type: "longtask", buffered: true });
    const sampleHeap = () => {
      const memory = (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory;
      if (memory) bench.heap = Math.max(bench.heap, memory.usedJSHeapSize);
    };
    setInterval(sampleHeap, 16);
    let last = 0;
    const frame = (now: number) => {
      if (bench.recording && last) bench.frames.push(now - last);
      last = now;
      sampleHeap();
      requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  });
}

async function overlayEndpoint(request: APIRequestContext, resultId: string) {
  const url = `${API_URL}/api/v1/analytics/${resultId}/overlay`;
  await request.get(url); // warm-up
  const times: number[] = [];
  let body: Buffer = Buffer.alloc(0);
  let status = 0;
  for (let i = 0; i < 6; i++) {
    const started = performance.now();
    const response = await request.get(url);
    body = await response.body();
    times.push(performance.now() - started);
    status = response.status();
  }
  times.sort((a, b) => a - b);
  return {
    status,
    median_ms: round((times[2]! + times[3]!) / 2),
    slowest_ms: round(times.at(-1)!),
    payload_bytes: body.length,
    payload_gzip_bytes: gzipSync(body).length,
  };
}

async function browserRun(page: Page, modelId: string, search = "") {
  await instrument(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/models/${modelId}/explore${search}`);
  const refused = page.getByRole("alert").filter({ hasText: "Too large to draw" });
  const drawn = page.waitForFunction(() => performance.getEntriesByName("pulse-render-end").length > 0, null, {
    timeout: RENDER_TIMEOUT_MS,
    polling: 50,
  });
  const outcome = await Promise.race([
    drawn.then(() => "drawn" as const),
    refused.waitFor({ timeout: RENDER_TIMEOUT_MS }).then(() => "refused" as const),
  ]).catch(() => "timeout" as const);

  const marks = await page.evaluate(() => {
    const at = (name: string) => performance.getEntriesByName(name).at(-1)?.startTime ?? null;
    const layoutStarts = performance.getEntriesByType("mark").filter((m) => m.name.startsWith("pulse-layout-start-"));
    const layoutEnds = performance.getEntriesByType("mark").filter((m) => m.name.startsWith("pulse-layout-end-"));
    return {
      fetch: performance.getEntriesByName("pulse-view-fetch").at(-1)?.duration ?? null,
      fetchEnd: at("pulse-view-fetch-end"),
      layoutStart: layoutStarts.at(-1)?.startTime ?? null,
      layoutEnd: layoutEnds.at(-1)?.startTime ?? null,
      renderEnd: at("pulse-render-end"),
      now: performance.now(),
    };
  });
  await page.waitForTimeout(500); // let trailing work land in the long-task record
  const bench = await page.evaluate(() => (window as unknown as { __bench: { longTasks: [number, number][]; heap: number } }).__bench);
  const until = (marks.renderEnd ?? marks.now) + 500;
  const tasks = bench.longTasks.filter(([start]) => start <= until).map(([, d]) => d);
  const result: Record<string, unknown> = {
    outcome,
    fetch_ms: marks.fetch === null ? null : round(marks.fetch),
    layout_ms: marks.layoutStart !== null && marks.layoutEnd !== null ? round(marks.layoutEnd - marks.layoutStart) : null,
    render_ms: marks.layoutEnd !== null && marks.renderEnd !== null ? round(marks.renderEnd - marks.layoutEnd) : null,
    ready_ms: marks.renderEnd === null ? null : round(marks.renderEnd),
    long_tasks: { count: tasks.length, total_ms: round(tasks.reduce((a, b) => a + b, 0)), max_ms: round(Math.max(0, ...tasks)) },
    peak_js_heap_mb: round(bench.heap / 1_048_576),
    drawn_nodes: await page.locator(".react-flow__node").count(),
  };
  if (outcome !== "drawn") return result;
  if (search.includes("measure=time")) {
    await page.waitForFunction(() => performance.getEntriesByName("pulse-timing-ready").length > 0, null, {
      timeout: RENDER_TIMEOUT_MS,
      polling: 50,
    });
    const timed = await page.evaluate(() => performance.getEntriesByName("pulse-timing-ready").at(-1)?.startTime ?? null);
    result.timing_ms = timed === null ? null : round(timed);
    const later = await page.evaluate(
      () => (window as unknown as { __bench: { longTasks: [number, number][] } }).__bench.longTasks,
    );
    const after = later.filter(([start]) => start > (marks.renderEnd ?? 0) && start <= (timed ?? 0) + 500);
    result.long_tasks_after_render = { count: after.length, max_ms: round(Math.max(0, ...after.map(([, d]) => d))) };
  }

  result.select_ms = await page.evaluate(() => {
    const node = document.querySelector<HTMLElement>(".react-flow__node");
    const target = document.getElementById("explorer-selection");
    if (!node || !target) return null;
    const name = (node.getAttribute("aria-label") ?? "").split(":")[0];
    return new Promise<number>((resolve) => {
      const started = performance.now();
      const observer = new MutationObserver(() => {
        if (target.querySelector("h2")?.textContent === name) {
          observer.disconnect();
          requestAnimationFrame(() => resolve(Math.round((performance.now() - started) * 10) / 10));
        }
      });
      observer.observe(target, { subtree: true, childList: true, characterData: true });
      node.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    });
  });

  // Zoom and pan over the drawing while every frame interval is recorded.
  const box = (await page.locator(".react-flow").boundingBox())!;
  const cx = box.x + box.width / 2;
  const cy = box.y + box.height / 2;
  await page.evaluate(() => {
    const bench = (window as unknown as { __bench: { recording: boolean; frames: number[] } }).__bench;
    bench.frames = [];
    bench.recording = true;
  });
  await page.mouse.move(cx, cy);
  for (let i = 0; i < 10; i++) {
    await page.mouse.wheel(0, i < 5 ? -120 : 120);
    await page.waitForTimeout(30);
  }
  await page.mouse.down();
  for (let i = 0; i < 30; i++) {
    await page.mouse.move(cx + 6 * i, cy + 3 * i);
    await page.waitForTimeout(16);
  }
  await page.mouse.up();
  await page.waitForTimeout(200);
  const frames = await page.evaluate(() => {
    const bench = (window as unknown as { __bench: { recording: boolean; frames: number[] } }).__bench;
    bench.recording = false;
    return bench.frames;
  });
  const sorted = [...frames].sort((a, b) => a - b);
  result.zoom_pan = {
    frames: frames.length,
    p50_ms: round(sorted[Math.floor(sorted.length * 0.5)] ?? 0),
    p95_ms: round(sorted[Math.floor(sorted.length * 0.95)] ?? 0),
    max_ms: round(sorted.at(-1) ?? 0),
    over_50ms: frames.filter((f) => f > 50).length,
  };
  return result;
}

for (const tier of TIERS) {
  test(`render ${tier.name}`, async ({ page, request, browser }) => {
    test.setTimeout(900_000);
    const modelId = await modelFor(request, tier);
    const api = await endpoint(request, modelId);
    expect([200, 422]).toContain(api.status);
    const resultId = MEASURE === "time" ? await analyse(request, modelId) : null;
    const overlay = resultId ? await overlayEndpoint(request, resultId) : null;
    const search = resultId ? `?measure=time&analytics=${resultId}` : "";
    const started = performance.now();
    // A view this engine should never be asked to draw may take the tab down: that is a
    // result to record (how long it lasted), not a failure of the benchmark.
    const browserResult = await browserRun(page, modelId, search).catch((error: Error) => {
      if (!/Target crashed|Target page, context or browser has been closed/.test(error.message)) throw error;
      return { outcome: "tab crashed", after_ms: Math.round(performance.now() - started) };
    });
    const record = {
      tier: tier.name,
      measure: MEASURE,
      model_id: modelId,
      api,
      overlay,
      browser: browserResult,
      machine: { cpu: os.cpus()[0]?.model, memory_gb: Math.round(os.totalmem() / 2 ** 30), platform: `${os.platform()} ${os.release()}` },
      chromium: browser.version(),
      at: new Date().toISOString(),
    };
    console.log(JSON.stringify(record));
    if (OUT) appendFileSync(OUT, `${JSON.stringify(record)}\n`);
  });
}
