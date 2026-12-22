import { apiGet, type VariantActivity, type VariantActivityPage } from "@/lib/api";

/** Every activity of a grouping, following its cursor, or null when a page failed. */
export async function everyActivity(groupingId: string): Promise<VariantActivity[] | null> {
  const items: VariantActivity[] = [];
  let cursor: string | null = null;
  do {
    const page: Awaited<ReturnType<typeof apiGet<VariantActivityPage>>> = await apiGet<VariantActivityPage>(
      `/api/v1/variant-groupings/${encodeURIComponent(groupingId)}/activities?limit=500${
        cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""
      }`,
    );
    if (page.kind !== "ok") return null;
    items.push(...page.data.items);
    cursor = page.data.next_cursor;
  } while (cursor);
  return items;
}
