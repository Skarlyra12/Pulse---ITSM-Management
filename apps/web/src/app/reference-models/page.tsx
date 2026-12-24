import type { Metadata } from "next";
import Link from "next/link";

import { ImportModel } from "@/components/conformance/ImportModel";
import { ModelList } from "@/components/conformance/ModelList";

import ui from "../ui.module.css";

export const metadata: Metadata = { title: "Reference models" };

export default function ReferenceModelsPage() {
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="models-title">
        <p>
          <Link href="/">Back to the datasets</Link>
        </p>
        <h1 id="models-title" className={ui.pageTitle}>
          Reference models
        </h1>
        <ModelList />
      </section>
      <section className={ui.section} aria-labelledby="import-title">
        <div className={ui.sectionHead}>
          <h2 id="import-title">Import</h2>
        </div>
        <ImportModel />
      </section>
    </div>
  );
}
