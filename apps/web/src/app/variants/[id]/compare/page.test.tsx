/** Loads that fail on the page that starts a comparison. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { callApi } from "@/lib/client";
import grouping from "@/test/variants/grouping.json";

import ComparePage from "./page";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  notFound: () => {
    throw new Error("not found");
  },
}));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const props = { params: Promise.resolve({ id: "g" }) };
const answer = (value: unknown) =>
  vi.mocked(apiGet).mockImplementation((async (path: string) =>
    path.includes("/activities") ? { kind: "unreachable" } : value) as typeof apiGet);

describe("the compare page", () => {
  it("is not found for a grouping that is gone", async () => {
    answer({ kind: "not_found" });
    await expect(ComparePage(props)).rejects.toThrow("not found");
  });

  it("shows only a message while the API is unavailable", async () => {
    answer({ kind: "unreachable" });
    render(await ComparePage(props));
    expect(screen.getByText("Comparisons cannot be shown while the API is unavailable")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Compare" })).toBeNull();
  });

  it("says when the activities did not load, on each side", async () => {
    answer({ kind: "ok", data: grouping });
    vi.mocked(callApi).mockReturnValue(new Promise(() => {}));
    render(await ComparePage(props));
    // First step and last step, of A and of B.
    expect(screen.getAllByText(/The activities could not be loaded/)).toHaveLength(4);
    expect(screen.getByRole("button", { name: "Compare" })).toBeTruthy();
  });
});
