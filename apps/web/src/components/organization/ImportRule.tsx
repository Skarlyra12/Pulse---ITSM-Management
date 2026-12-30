"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { importRule, RULE_HELP, ruleHref } from "@/lib/organization";

import ui from "../../app/ui.module.css";
import styles from "./organization.module.css";

/** A text area and a file chooser that fills it. A refusal is said at the form. */
export function ImportRule() {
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
    const outcome = await importRule(document);
    if (outcome.kind === "ok") {
      router.push(ruleHref(outcome.rule.id));
      return;
    }
    setError(outcome.sentence);
    setBusy(false);
  }

  const described = `rule-help${error ? " rule-error" : ""}`;
  return (
    <form className={ui.form} onSubmit={submit}>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="rule-document">
          Rule document
        </label>
        <textarea
          id="rule-document"
          className={styles.textarea}
          value={document}
          spellCheck={false}
          aria-describedby={described}
          aria-invalid={error ? true : undefined}
          onChange={(event) => setDocument(event.target.value)}
        />
        <p id="rule-help" className={ui.hint}>
          {RULE_HELP}
        </p>
      </div>
      <div className={ui.field}>
        <label className={ui.label} htmlFor="rule-file">
          Fill from a file
        </label>
        <input
          id="rule-file"
          className={styles.file}
          type="file"
          accept=".json,application/json"
          onChange={(event) => void choose(event.target.files?.[0])}
        />
      </div>
      <div className={ui.actions}>
        <button type="submit" className={ui.buttonPrimary} disabled={busy} aria-describedby={error ? "rule-error" : undefined}>
          Import rule
        </button>
      </div>
      {error ? (
        <div id="rule-error" className={`${ui.notice} ${styles.wrap}`} role="alert">
          <p>{error}</p>
        </div>
      ) : null}
    </form>
  );
}
