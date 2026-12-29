import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { getPresentation } from "@/lib/api";

import { PseudonymNotice } from "./PseudonymNotice";

vi.mock("@/lib/api", () => ({ getPresentation: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const NOTICE =
  "Resource names are replaced by pseudonyms in this deployment. " +
  "A pseudonym is the same on every page of one dataset. " +
  "Pseudonyms are not anonymity: other fields of a log can still hold names, " +
  "and a resource can still be recognised by what it did.";

describe("PseudonymNotice", () => {
  it("says that resources are pseudonyms, and that this does not hide who they are", async () => {
    vi.mocked(getPresentation).mockResolvedValue({ resource_names: "pseudonymised" });
    render(<PseudonymNotice />);
    expect(await screen.findByText(NOTICE)).toBeTruthy();
  });

  it("shows nothing when names are shown as recorded", async () => {
    vi.mocked(getPresentation).mockResolvedValue({ resource_names: "recorded" });
    const { container } = render(<PseudonymNotice />);
    await act(async () => {});
    expect(getPresentation).toHaveBeenCalled();
    expect(container.textContent).toBe("");
  });

  it("says that the mode cannot be read, and does not guess it", async () => {
    vi.mocked(getPresentation).mockRejectedValue(new Error("no answer"));
    render(<PseudonymNotice />);
    expect((await screen.findByRole("alert")).textContent).toBe(
      "Whether this deployment replaces resource names by pseudonyms cannot be read",
    );
    expect(screen.queryByText(NOTICE)).toBeNull();
  });
});
