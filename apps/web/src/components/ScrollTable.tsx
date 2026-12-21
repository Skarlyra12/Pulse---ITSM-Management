"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

import ui from "../app/ui.module.css";

/**
 * The shared wrapper of a table that may scroll sideways (TB-20).
 *
 * While its content is wider than itself it is a named region that the keyboard can reach,
 * so that its hidden part can be scrolled with the arrow keys. While nothing scrolls it is
 * a plain box, so that keyboard users do not stop at it.
 */
export function ScrollTable({ label, children }: { label: string; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null);
  const [scrolls, setScrolls] = useState(false);

  useEffect(() => {
    const element = box.current;
    if (!element) return;
    const measure = () => setScrolls(element.scrollWidth > element.clientWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    // The box changes with the window; its content, with the data and the font.
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    for (const child of Array.from(element.children)) observer.observe(child);
    return () => observer.disconnect();
  }, [children]);

  return scrolls ? (
    <div ref={box} className={ui.tableWrap} role="region" aria-label={label} tabIndex={0}>
      {children}
    </div>
  ) : (
    <div ref={box} className={ui.tableWrap}>
      {children}
    </div>
  );
}
