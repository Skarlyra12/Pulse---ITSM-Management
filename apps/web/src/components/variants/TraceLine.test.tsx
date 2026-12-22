import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import ranking from "@/test/variants/ranking.json";

import { TraceLine } from "./TraceLine";

afterEach(cleanup);

describe("the trace line", () => {
  it("is a named list that says which time a repeated activity occurs", () => {
    const steps = ranking.items[1]!.variant.first_steps; // Check, Check
    render(<TraceLine label="Steps of variant 2" steps={steps} />);
    const items = within(screen.getByRole("list", { name: "Steps of variant 2" })).getAllByRole("listitem");
    expect(items.map((item) => item.textContent)).toEqual(["Check", "Check (2)2nd time"]);
    expect(screen.getByText("(2)").getAttribute("aria-hidden")).toBe("true");
  });

  it("links to the variant for the steps it leaves out", () => {
    render(<TraceLine label="Steps of variant 1" steps={["Check"]} hidden={9} moreHref="/variants/g/variants/1" />);
    expect(screen.getByRole("link", { name: "and 9 more" }).getAttribute("href")).toBe("/variants/g/variants/1");
  });
});
