import { type APIRequestContext, expect, test } from "@playwright/test";

import { API_URL } from "../playwright.config";
import { analyse, discover, importCsv, removeDataset, sample } from "../support/models";
import { get, labels, MAPPING } from "../support/organization";

// Every page that shows a resource, in the mode that the deployment says it is in (ADR-0048):
// recorded names and no notice, or codes, the notice and no recorded name. The names are those of
// two committed synthetic logs, in the order of their numbers in an analysis. This is the only spec
// that writes them: every other one takes its labels from the API.
const NAMES = ["Service Desk L1", "Network Ops", "Database Team", "Workplace Support", "Identity & Access"];
// The executions of an activity are shown only when the log has start events for it, which
// itsm-tiny has not. In the lifecycle fixture the first of these starts Diagnose and the second
// completes it.
const PAIRED = ["Team Amber", "Team Birch"];
const CODE = /^R-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/;
const NOTICE =
  "Resource names are replaced by pseudonyms in this deployment. A pseudonym is the same on every page of one " +
  "dataset. Pseudonyms are not anonymity: other fields of a log can still hold names, and a resource can still " +
  "be recognised by what it did.";

const datasets: string[] = [];

test.afterAll(async ({ request }) => {
  for (const id of datasets) await removeDataset(request, id);
});

/** The ID of the dataset's analysis, computed now. */
async function analysisOf(request: APIRequestContext, dataset: string): Promise<string> {
  const response = await request.post(`${API_URL}/api/v1/datasets/${dataset}/organization`);
  expect([200, 202]).toContain(response.status());
  const { id } = (await response.json()) as { id: string };
  const job = () => get<{ status: string; outcome_id: string }>(request, `/organization-jobs/${id}`);
  await expect.poll(async () => (await job()).status, { timeout: 300_000 }).toBe("completed");
  return (await job()).outcome_id;
}

test("every page with a resource shows it as the deployment says", async ({ page, request }) => {
  test.setTimeout(600_000);
  const { resource_names: mode } = await get<{ resource_names: string }>(request, "/presentation");
  expect(["recorded", "pseudonymised"]).toContain(mode);

  /** Imports a committed log and discovers its model. */
  const prepared = async (name: string, file: string) => {
    const dataset = await importCsv(request, `e2e-resource-names-${name}-${Date.now()}`, sample(file), MAPPING);
    datasets.push(dataset);
    return { dataset, model: await discover(request, dataset) };
  };
  const tiny = await prepared("tiny", "itsm-tiny/events.csv");
  const paired = await prepared("paired", "organization-fixtures/lifecycle/events.csv");
  const analyticsId = await analyse(request, paired.model);
  const activityId = async (modelId: string, activity: string) => {
    const found = await get<{ items: { id: string; activity: string }[] }>(
      request,
      `/models/${modelId}/activities?limit=500`,
    );
    return found.items.find((item) => item.activity === activity)!.id;
  };
  const resolve = await activityId(tiny.model, "Resolve");
  const diagnose = await activityId(paired.model, "Diagnose");

  // One label for each resource of a dataset, the same on every page.
  const analysisId = await analysisOf(request, tiny.dataset);
  const shown = await labels(request, analysisId);
  expect(shown.size).toBe(NAMES.length);
  const pairedShown = await labels(request, await analysisOf(request, paired.dataset));
  for (const [labelsOf, names] of [[shown, NAMES], [pairedShown, PAIRED]] as const) {
    for (const [index, name] of names.entries()) {
      if (mode === "recorded") expect(labelsOf.get(index + 1)).toBe(name);
      else expect(labelsOf.get(index + 1)).toMatch(CODE);
    }
  }
  const of = (...numbers: number[]) => numbers.map((number) => shown.get(number)!);

  // Each page with a resource, and the labels of the resources that it shows.
  const visited: [string, string[]][] = [
    [`/datasets/${tiny.dataset}?case=INC-2`, of(1, 2, 3)],
    [`/models/${tiny.model}/activities/${resolve}`, of(2, 4, 5)],
    [`/analytics/${analyticsId}/activities/${diagnose}`, [pairedShown.get(1)!, pairedShown.get(2)!]],
    [`/organization/${analysisId}`, of(1, 2, 3, 4, 5)],
    [`/organization/${analysisId}/resources/1`, of(1, 2, 3, 4, 5)],
    [`/organization/${analysisId}/handovers?from=1`, of(1, 2, 3, 4, 5)],
    [`/organization/${analysisId}/cases?resource=1`, of(1)],
    [`/organization/${analysisId}/case?case=INC-1`, of(1, 2)],
  ];
  for (const [address, expected] of visited) {
    await page.goto(address);
    for (const label of expected) {
      await expect(page.getByText(label).first(), address).toBeVisible();
    }
    // The notice reads the mode by itself, after the list.
    await page.waitForLoadState("networkidle");
    if (mode === "recorded") {
      await expect(page.getByText(/Pseudonyms are not anonymity/), address).toHaveCount(0);
    } else {
      await expect(page.getByText(NOTICE).first(), address).toBeVisible();
      const html = await page.content();
      for (const name of [...NAMES, ...PAIRED]) {
        expect(html, `${address} holds a recorded name`).not.toContain(name.replace("&", "&amp;"));
      }
    }
  }
});
