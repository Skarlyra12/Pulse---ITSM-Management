import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ScrollTable } from "./ScrollTable";

type Observer = { callback: () => void; disconnected: boolean };
let observers: Observer[] = [];

/** jsdom has no layout: the widths are set by hand, as a browser would report them. */
function widths(scroll: number, client: number) {
  vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(scroll);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(client);
}

beforeEach(() => {
  observers = [];
  vi.stubGlobal(
    "ResizeObserver",
    class {
      private readonly entry: Observer;
      constructor(callback: () => void) {
        this.entry = { callback, disconnected: false };
        observers.push(this.entry);
      }
      observe() {}
      unobserve() {}
      disconnect() {
        this.entry.disconnected = true;
      }
    },
  );
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function table() {
  return (
    <ScrollTable label="Events">
      <table>
        <tbody>
          <tr>
            <td>x</td>
          </tr>
        </tbody>
      </table>
    </ScrollTable>
  );
}

describe("ScrollTable", () => {
  it("is a named, focusable region when its content is wider than itself", () => {
    widths(900, 400);
    render(table());

    const region = screen.getByRole("region", { name: "Events" });
    expect(region.tabIndex).toBe(0);
  });

  it("is not a stop for the keyboard when nothing scrolls", () => {
    widths(400, 400);
    render(table());

    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.queryByRole("region")).toBeNull();
    expect(screen.getByRole("table").closest("div")?.hasAttribute("tabindex")).toBe(false);
  });

  it("follows the width: it becomes focusable when the table outgrows it", () => {
    widths(400, 400);
    render(table());
    expect(screen.queryByRole("region")).toBeNull();

    widths(900, 400);
    act(() => observers.forEach((observer) => observer.callback()));

    expect(screen.getByRole("region", { name: "Events" }).tabIndex).toBe(0);
  });

  it("keeps the focus while it has it, and lets go of it when it loses it", () => {
    widths(900, 400);
    render(table());
    const region = screen.getByRole("region", { name: "Events" });
    act(() => region.focus());
    expect(document.activeElement).toBe(region);

    widths(400, 400); // the table narrows while the box has the focus
    act(() => observers.forEach((observer) => observer.callback()));

    expect(screen.getByRole("region", { name: "Events" })).toBe(region);
    expect(region.tabIndex).toBe(0);
    expect(document.activeElement).toBe(region);

    act(() => region.blur());

    expect(screen.queryByRole("region")).toBeNull();
    expect(region.hasAttribute("tabindex")).toBe(false);
  });

  it("stops observing when it is removed", () => {
    widths(400, 400);
    const { unmount } = render(table());
    unmount();

    expect(observers.length).toBeGreaterThan(0);
    expect(observers.every((observer) => observer.disconnected)).toBe(true);
  });
});
