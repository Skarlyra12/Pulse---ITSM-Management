"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { importModel, modelHref } from "@/lib/conformance";

import ui from "../../app/ui.module.css";
import styles from "./conformance.module.css";

/** A text area and a file chooser that fills it. A refusal is said at the form. */
export function ImportModel() {
  const router = useRouter();
  const [document, setDocument] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function choose(file: File | undefined) {
    if (!file) return;
    try {
      // Fatal: a file in another encoding is refused here, never imported with altered names.
      setDocument(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
      setError(null);
    } catch {
      setError("The file could not be read.");
    }
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const outcome = await importModel(document);
    if (outcome.kind === "ok") {
      router.push(modelHref(outcome.model.id));
      return;
    }
    setError(outcome.sentence);
    setBusy(false);
  }

  const described = `model-help${error ? " model-error" : ""}`;
  return (
    <form className={ui.form} onSubmit={submit}>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="model-document">
          Model document
        </label>
        <textarea
          id="model-document"
          className={styles.textarea}
          value={document}
          spellCheck={false}
          aria-describedby={described}
          aria-invalid={error ? true : undefined}
          onChange={(event) => setDocument(event.target.value)}
        />
        <p id="model-help" className={ui.hint}>
          A model is a JSON document in Pulse&apos;s format. It says which completed activities may follow which.
        </p>
      </div>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="model-file">
          Fill from a file
        </label>
        <input
          id="model-file"
          className={styles.file}
          type="file"
          accept=".json,application/json"
          onChange={(event) => void choose(event.target.files?.[0])}
        />
      </div>
      <div className={ui.actions}>
        <button type="submit" className={ui.buttonPrimary} disabled={busy} aria-describedby={error ? "model-error" : undefined}>
          Import model
        </button>
      </div>
      {error ? (
        <div id="model-error" className={`${ui.notice} ${styles.wrap}`} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </form>
  );
}
