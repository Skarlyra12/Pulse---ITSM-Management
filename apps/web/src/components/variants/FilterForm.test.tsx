import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NO_FILTER } from "@/lib/variants";
import activities from "@/test/variants/activities.json";

import { FilterForm } from "./FilterForm";

afterEach(cleanup);

const names = activities.items.filter((item) => item.steps > 0).map((item) => item.activity);
const group = (name: string) => within(screen.getByRole("group", { name }));

function form(props: Partial<Parameters<typeof FilterForm>[0]> = {}) {
  const onApply = vi.fn();
  render(<FilterForm filter={NO_FILTER} activities={names} activitiesFailed={false} onApply={onApply} {...props} />);
  return onApply;
}

describe("the filter form", () => {
  it("hands over UTC times and the chosen steps, by keyboard alone", async () => {
    const user = userEvent.setup();
    const onApply = form();
    screen.getByLabelText("From").focus();
    await user.keyboard("2026-03-02");
    group("Last step").getByRole("checkbox", { name: "Check" }).focus();
    await user.keyboard(" ");
    screen.getByRole("button", { name: "Apply the filter" }).focus();
    await user.keyboard("{Enter}");
    expect(onApply).toHaveBeenCalledWith({
      from: "2026-03-02T00:00:00Z",
      to: null,
      starts_with: [],
      ends_with: ["Check"],
    });
    expect(screen.getByText(/does not prove that a case is finished/)).toBeTruthy();
  });

  it("puts an error at its control without repeating the value", async () => {
    const user = userEvent.setup();
    const onApply = form();
    const from = screen.getByLabelText("From");
    await user.type(from, "next week{Enter}");
    expect(onApply).not.toHaveBeenCalled();
    const alert = screen.getByRole("alert");
    expect(from.getAttribute("aria-describedby")!.split(" ")).toContain(alert.id);
    expect(alert.textContent).not.toContain("next week");
  });

  it("refuses a period that ends before it starts", async () => {
    const user = userEvent.setup();
    const onApply = form();
    await user.type(screen.getByLabelText("From"), "2026-03-03");
    await user.type(screen.getByLabelText("To"), "2026-03-02{Enter}");
    expect(onApply).not.toHaveBeenCalled();
    expect(screen.getByRole("alert").textContent).toBe("To has to be later than From");
  });

  it("marks each control whose value in the address cannot be read", () => {
    form({ unreadable: ["From", "Last step"] });
    const describedBy = (element: Element) =>
      element
        .getAttribute("aria-describedby")!
        .split(" ")
        .map((id) => document.getElementById(id)!.textContent)
        .join(" ");
    for (const control of [
      screen.getByLabelText("From"),
      screen.getByLabelText("Narrow the list of last step activities"),
    ]) {
      expect(control.getAttribute("aria-invalid")).toBe("true");
      expect(describedBy(control)).toContain("cannot be read");
    }
    expect(screen.getByLabelText("To").getAttribute("aria-invalid")).toBeNull();
  });

  it("ties the time format to both inputs", () => {
    form();
    for (const name of ["From", "To"]) {
      const id = screen.getByLabelText(name).getAttribute("aria-describedby")!;
      expect(document.getElementById(id)!.textContent).toContain("2026-03-02 09:00:00");
    }
  });

  const disclosure = (step: "First step" | "Last step") =>
    screen.getByText(new RegExp(`^${step}: `), { selector: "summary" }).closest("details")!;

  it("keeps the step lists closed, and says in each summary what is chosen", async () => {
    const user = userEvent.setup();
    form({ activities: ["Register", "Check", "Close"] });
    expect(disclosure("First step").open).toBe(false);
    expect(disclosure("Last step").open).toBe(false);
    const summary = disclosure("First step").querySelector("summary")!;
    expect(summary.textContent).toBe("First step: any activity");
    await user.click(summary);
    expect(disclosure("First step").open).toBe(true);
    await user.click(group("First step").getByRole("checkbox", { name: "Register" }));
    expect(summary.textContent).toBe("First step: Register");
    await user.click(group("First step").getByRole("checkbox", { name: "Check" }));
    await user.click(group("First step").getByRole("checkbox", { name: "Close" }));
    expect(summary.textContent).toBe("First step: Register and 2 more");
  });

  it("keeps the disclosure and the focus when the filter is applied and cleared", async () => {
    const user = userEvent.setup();
    const view = render(
      <FilterForm filter={NO_FILTER} activities={names} activitiesFailed={false} onApply={() => {}} />,
    );
    await user.click(disclosure("First step").querySelector("summary")!);
    const apply = screen.getByRole("button", { name: "Apply the filter" });
    await user.click(apply);
    for (const filter of [{ ...NO_FILTER, starts_with: ["Check"] }, NO_FILTER]) {
      view.rerender(<FilterForm filter={filter} activities={names} activitiesFailed={false} onApply={() => {}} />);
      expect(disclosure("First step").open).toBe(true);
      expect(document.activeElement).toBe(apply);
    }
  });

  it("opens a disclosure that has an error, with the error outside it", () => {
    form({ unreadable: ["Last step"] });
    expect(disclosure("Last step").open).toBe(true);
    expect(disclosure("First step").open).toBe(false);
    expect(screen.getByRole("alert").closest("details")).toBeNull();
  });

  it("opens a closed disclosure each time submitting finds an error there", async () => {
    const user = userEvent.setup();
    const many = Array.from({ length: 51 }, (_, i) => `a${i}`);
    form({ filter: { ...NO_FILTER, starts_with: many }, activities: many });
    const submit = screen.getByRole("button", { name: "Apply the filter" });
    for (let round = 0; round < 2; round++) {
      await user.click(submit);
      expect(disclosure("First step").open).toBe(true);
      expect(screen.getByRole("alert").textContent).toBe("Choose at most 50 activities");
      await user.click(disclosure("First step").querySelector("summary")!);
      expect(disclosure("First step").open).toBe(false);
    }
  });

  it("writes field errors in their own style, not that of a status label", async () => {
    form({ unreadable: ["From", "Last step"] });
    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(2);
    for (const alert of alerts) expect(alert.className).toContain("fieldError");
  });

  it("narrows the list of activities", async () => {
    form();
    await userEvent.type(screen.getByLabelText("Narrow the list of first step activities"), "zz");
    expect(group("First step").queryByRole("checkbox")).toBeNull();
    expect(group("First step").getByText("No activity matches")).toBeTruthy();
  });

  it("shows what the address holds", () => {
    form({ filter: { from: "2026-03-02T09:00:00Z", to: null, starts_with: ["Check"], ends_with: [] } });
    expect((screen.getByLabelText("From") as HTMLInputElement).value).toBe("2026-03-02 09:00:00");
    expect((group("First step").getByRole("checkbox", { name: "Check" }) as HTMLInputElement).checked).toBe(true);
  });

  it("says when the activities did not load, instead of offering none", () => {
    form({ activities: [], activitiesFailed: true });
    const notices = screen.getAllByText(/The activities could not be loaded/);
    expect(notices).toHaveLength(2);
    // Seen without opening anything.
    for (const notice of notices) expect(notice.closest("details")).toBeNull();
    expect(screen.queryByRole("checkbox")).toBeNull();
  });
});
