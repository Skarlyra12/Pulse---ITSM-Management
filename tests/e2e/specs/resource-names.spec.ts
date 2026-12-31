import { type APIRequestContext, expect, test } from "@playwright/test";

import { API_URL } from "../playwright.config";
import { analyse, discover, importCsv, removeDataset, sample } from "../support/models";
import { get, labels, MAPPING } from "../support/organization";

// Every page that shows a resource, in the mode that the deployment says it is in (ADR-0048):
// recorded names and no notice, or codes, the notice and no recorded name. The names are those of
// the committed synthetic log itsm-tiny, in the order of their numbers in an analysis. This is the
// only spec that writes them: every other one takes its labels from the API.
const NAMES = ["Service Desk L1", "Network Ops", "Database Team", "Workplace Support", "Identity & Access"];
const CODE = /^R-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$/;
const NOTICE =
  "Resource names are replaced by pseudonyms in this deployment. A pseudonym is the same on every page of one " +
  "dataset. Pseudonyms are not anonymity: other fields of a log can still hold names, and a resource can still " +
  "be recognised by what it did.";

let datasetId = "";

test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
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

  datasetId = await importCsv(request, `e2e-resource-names-${Date.now()}`, sample("itsm-tiny/events.csv"), MAPPING);
  const modelId = await discover(request, datasetId);
  const analyticsId = await analyse(request, modelId);
  const analysisId = await analysisOf(request, datasetId);
  const activities = await get<{ items: { id: string; activity: string }[] }>(
    request,
    `/models/${modelId}/activities?limit=500`,
  );
  const resolve = activities.items.find((item) => item.activity === "Resolve")!.id;

  // One label for each resource of the dataset, the same on every page.
  const shown = await labels(request, analysisId);
  expect(shown.size).toBe(NAMES.length);
  for (const [number, label] of shown) {
    if (mode === "recorded") expect(label).toBe(NAMES[number - 1]);
    else expect(label).toMatch(CODE);
  }

  // Each page with a resource, and the numbers of the resources that it shows.
  const visited: [string, number[]][] = [
    [`/datasets/${datasetId}?case=INC-2`, [1, 2, 3]],
    [`/models/${modelId}/activities/${resolve}`, [2, 4, 5]],
    [`/analytics/${analyticsId}/activities/${resolve}`, [2, 4, 5]],
    [`/organization/${analysisId}`, [1, 2, 3, 4, 5]],
    [`/organization/${analysisId}/resources/1`, [1, 2, 3, 4, 5]],
    [`/organization/${analysisId}/handovers?from=1`, [1, 2, 3, 4, 5]],
    [`/organization/${analysisId}/cases?resource=1`, [1]],
    [`/organization/${analysisId}/case?case=INC-1`, [1, 2]],
  ];
  for (const [address, numbers] of visited) {
    await page.goto(address);
    for (const number of numbers) {
      await expect(page.getByText(shown.get(number)!).first(), address).toBeVisible();
    }
    // The notice reads the mode by itself, after the list.
    await page.waitForLoadState("networkidle");
    if (mode === "recorded") {
      await expect(page.getByText(/Pseudonyms are not anonymity/), address).toHaveCount(0);
    } else {
      await expect(page.getByText(NOTICE).first(), address).toBeVisible();
      const html = await page.content();
      for (const name of NAMES) {
        expect(html, `${address} holds a recorded name`).not.toContain(name.replace("&", "&amp;"));
      }
    }
  }
});
