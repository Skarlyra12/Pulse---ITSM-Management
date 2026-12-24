import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { DeleteModel } from "@/components/conformance/DeleteModel";
import { ModelResults } from "@/components/conformance/ModelResults";
import { Outline } from "@/components/conformance/Outline";
import styles from "@/components/conformance/conformance.module.css";
import { apiGet, type ReferenceModel } from "@/lib/api";
import { modelCountsWords } from "@/lib/conformance";

import ui from "../../ui.module.css";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Reference model" };

export default async function ReferenceModelPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = await apiGet<ReferenceModel>(`/api/v1/reference-models/${encodeURIComponent(id)}`);
  if (found.kind === "not_found") notFound();
  if (found.kind === "unreachable") {
    return <p className={ui.summary}>The model cannot be shown while the API is unavailable</p>;
  }
  const model = found.data;
  return (
    <div className={ui.stack}>
      <section className={ui.section} aria-labelledby="model-title">
        <p>
          <Link href="/reference-models">Back to the reference models</Link>
        </p>
        <h1 id="model-title" className={`${ui.pageTitle} ${styles.wrap}`}>
          {model.name}
        </h1>
        <p className={ui.summary}>{modelCountsWords(model)}</p>
        <p className={`${ui.meta} ${styles.wrap}`}>checksum {model.checksum}</p>
      </section>
      <section className={ui.section} aria-labelledby="outline-title">
        <div className={ui.sectionHead}>
          <h2 id="outline-title">Outline</h2>
        </div>
        <Outline model={model.model} />
      </section>
      <section className={ui.section} aria-labelledby="results-title">
        <div className={ui.sectionHead}>
          <h2 id="results-title">Results that use it</h2>
        </div>
        <ModelResults modelId={model.id} />
      </section>
      <section className={ui.section} aria-labelledby="delete-title">
        <h2 id="delete-title" className={ui.label}>
          Delete
        </h2>
        <DeleteModel model={model} />
      </section>
    </div>
  );
}
