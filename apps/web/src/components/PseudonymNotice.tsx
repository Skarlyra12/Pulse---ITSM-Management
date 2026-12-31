"use client";

import { useEffect, useState } from "react";

import { getPresentation, type Presentation } from "@/lib/api";

import ui from "../app/ui.module.css";

type Mode = Presentation["resource_names"] | "reading" | "unreadable";

/**
 * Stands above a table that shows resources. It says that they are pseudonyms when the API
 * says so, and that this cannot be read when the read fails (ADR-0048).
 */
export function PseudonymNotice() {
  const [mode, setMode] = useState<Mode>("reading");

  useEffect(() => {
    let cancelled = false;
    getPresentation()
      .then(({ resource_names }) => {
        if (!cancelled) setMode(resource_names);
      })
      .catch(() => {
        if (!cancelled) setMode("unreadable");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (mode === "unreadable") {
    return (
      <div className={ui.notice} role="alert">
        <p>Whether this deployment replaces resource names by pseudonyms cannot be read</p>
      </div>
    );
  }
  if (mode !== "pseudonymised") return null;
  return (
    <p className={ui.body}>
      Resource names are replaced by pseudonyms in this deployment. A pseudonym is the same on every page
      of one dataset. Pseudonyms are not anonymity: other fields of a log can still hold names, and a
      resource can still be recognised by what it did.
    </p>
  );
}
