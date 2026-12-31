import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getPresentation } from "@/lib/api";

import { ActivityEvents } from "./ActivityEvents";

vi.mock("@/lib/api", () => ({ getPresentation: vi.fn() }));
vi.mock("@/lib/usePaged", () => ({
  usePaged: () => ({ items: [], next: null, loading: false, error: null, loadMore: vi.fn() }),
}));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

describe("the events of an activity", () => {
  it("says that resources are pseudonyms when the API says so", async () => {
    vi.mocked(getPresentation).mockResolvedValue({ resource_names: "pseudonymised" });
    render(<ActivityEvents path="/x" />);
    expect(await screen.findByText(/Pseudonyms are not anonymity/)).toBeTruthy();
  });

  it("says nothing about pseudonyms when names are shown as recorded", async () => {
    vi.mocked(getPresentation).mockResolvedValue({ resource_names: "recorded" });
    render(<ActivityEvents path="/x" />);
    await act(async () => {});
    expect(getPresentation).toHaveBeenCalled();
    expect(screen.queryByText(/pseudonym/i)).toBeNull();
  });
});
