import type { Metadata } from "next";

import ui from "../ui.module.css";
import { ImportFlow } from "./ImportFlow";

export const metadata: Metadata = { title: "Import event log" };

export default function ImportPage() {
  return (
    <div className={ui.stack}>
      <div className={ui.section}>
        <h1 className={ui.pageTitle}>Import an event log</h1>
        <p className={ui.body}>
          Pulse reads CSV, JSON and XES. Nothing is published until every record has been
          validated, and the quality report lists every record that was rejected, and why.
        </p>
      </div>
      <ImportFlow />
    </div>
  );
}
