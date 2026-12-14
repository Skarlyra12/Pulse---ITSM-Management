"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useCallback, useId, useMemo, useRef, useState } from "react";

import type { IngestionJob, Schemas } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { bytes } from "@/lib/format";

import ui from "../ui.module.css";
import styles from "./import.module.css";

type Preview = Schemas["PreviewResult"];
type Encoding = "utf-8" | "utf-8-sig" | "utf-16" | "latin-1" | "cp1252";
// Sent inside the multipart `options` field, so the contract carries them as text.
type CsvOptions = { delimiter: string; quote_char: string; encoding: Encoding };
type Mapping = {
  case_id: string;
  activity: string;
  timestamp: string;
  resource: string | null;
  lifecycle: string | null;
  attributes: string[];
};

const PREVIEW_BYTES = 1024 * 1024;
const DELIMITERS: { value: string; label: string }[] = [
  { value: ",", label: "Comma  ," },
  { value: ";", label: "Semicolon  ;" },
  { value: "\t", label: "Tab" },
  { value: "|", label: "Pipe  |" },
];
const ENCODINGS: Encoding[] = ["utf-8", "utf-8-sig", "utf-16", "latin-1", "cp1252"];
const ROLES = [
  { key: "case_id", label: "Case ID", required: true },
  { key: "activity", label: "Activity", required: true },
  { key: "timestamp", label: "Timestamp", required: true },
  { key: "resource", label: "Resource", required: false },
  { key: "lifecycle", label: "Lifecycle", required: false },
] as const;
type Role = (typeof ROLES)[number]["key"];

function ProblemNotice({ problem }: { problem: ApiProblem | string }) {
  if (typeof problem === "string") {
    return (
      <div className={ui.notice} role="alert">
        <p>{problem}</p>
      </div>
    );
  }
  return (
    <div className={ui.notice} role="alert">
      <p>
        <strong>{problem.title}</strong>
        {problem.detail ? ` · ${problem.detail}` : ""}
      </p>
      {problem.requestId ? <p className={ui.meta}>Request {problem.requestId}</p> : null}
    </div>
  );
}

function emptyMapping(): Mapping {
  return { case_id: "", activity: "", timestamp: "", resource: null, lifecycle: null, attributes: [] };
}

export function ImportFlow() {
  const router = useRouter();
  const ids = {
    file: useId(),
    name: useId(),
    tsFormat: useId(),
    zone: useId(),
    role: useId(),
    delimiter: useId(),
    encoding: useId(),
  };
  const [file, setFile] = useState<File | null>(null);
  const [csv, setCsv] = useState<CsvOptions>({ delimiter: ",", quote_char: '"', encoding: "utf-8" });
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Mapping>(emptyMapping);
  const [datasetName, setDatasetName] = useState("");
  const [policy, setPolicy] = useState<"strict" | "permissive">("strict");
  const [timestampFormat, setTimestampFormat] = useState("");
  const [assumeTimezone, setAssumeTimezone] = useState("");
  const [problem, setProblem] = useState<ApiProblem | string | null>(null);
  const [busy, setBusy] = useState<"preview" | "upload" | null>(null);
  // Only the latest preview request may update the form; earlier answers are stale.
  const latestPreview = useRef(0);

  const inspect = useCallback(async (chosen: File, csvOptions: CsvOptions) => {
    const request = ++latestPreview.current;
    setBusy("preview");
    setProblem(null);
    const form = new FormData();
    form.append("file", chosen.slice(0, PREVIEW_BYTES), chosen.name);
    form.append("options", JSON.stringify({ csv: csvOptions, partial: chosen.size > PREVIEW_BYTES }));
    try {
      const result = await callApi<Preview>("/api/v1/ingestions/preview", {
        method: "POST",
        body: form,
      });
      if (request !== latestPreview.current) return;
      setPreview(result);
      const suggested = result.suggested_mapping;
      setMapping(
        suggested
          ? {
              ...emptyMapping(),
              ...suggested,
              resource: suggested.resource ?? null,
              lifecycle: suggested.lifecycle ?? null,
              attributes: suggested.attributes ?? [],
            }
          : emptyMapping(),
      );
    } catch (error) {
      if (request !== latestPreview.current) return;
      setPreview(null);
      setProblem(error instanceof ApiProblem ? error : "The file could not be inspected.");
    } finally {
      if (request === latestPreview.current) setBusy(null);
    }
  }, []);

  function chooseFile(chosen: File | null) {
    setFile(chosen);
    setPreview(null);
    if (!chosen) return;
    setDatasetName(chosen.name.replace(/\.[^.]+$/, "").slice(0, 200));
    void inspect(chosen, csv);
  }

  function changeCsv(next: CsvOptions) {
    setCsv(next);
    if (file) void inspect(file, next);
  }

  function assign(role: Role, field: string) {
    setMapping((current) => {
      const value = field === "" ? (role === "resource" || role === "lifecycle" ? null : "") : field;
      const next: Mapping = { ...current, [role]: value };
      next.attributes = current.attributes.filter((name) => name !== field);
      return next;
    });
  }

  function toggleAttribute(field: string, checked: boolean) {
    setMapping((current) => ({
      ...current,
      attributes: checked
        ? [...current.attributes, field]
        : current.attributes.filter((name) => name !== field),
    }));
  }

  const roleFields = useMemo(
    () => new Set(ROLES.map(({ key }) => mapping[key]).filter((value): value is string => !!value)),
    [mapping],
  );
  const missingRoles = ROLES.filter(({ key, required }) => required && !mapping[key]).map(
    ({ label }) => label,
  );

  async function start(event: FormEvent) {
    event.preventDefault();
    if (!file || !preview) return;
    if (missingRoles.length > 0) {
      setProblem(`Choose a source field for: ${missingRoles.join(", ")}.`);
      return;
    }
    setBusy("upload");
    setProblem(null);
    const options = {
      dataset_name: datasetName,
      format: preview.format,
      csv,
      mapping,
      timestamp_format: timestampFormat.trim() || null,
      assume_timezone: assumeTimezone.trim() || null,
      policy,
    };
    const form = new FormData();
    form.append("file", file, file.name);
    form.append("options", JSON.stringify(options));
    try {
      const job = await callApi<IngestionJob>("/api/v1/ingestions", { method: "POST", body: form });
      router.push(`/ingestions/${job.id}`);
    } catch (error) {
      setProblem(error instanceof ApiProblem ? error : "The import could not be started.");
      setBusy(null);
    }
  }

  return (
    <form className={ui.form} onSubmit={start} aria-busy={busy !== null}>
      <section className={ui.section} aria-labelledby="step-file">
        <h2 id="step-file" className={styles.step}>
          1 · Source file
        </h2>
        <div className={ui.field}>
          <label htmlFor={ids.file} className={ui.label}>
            Event log (CSV, JSON or XES)
          </label>
          <input
            id={ids.file}
            name="file"
            type="file"
            className={styles.file}
            onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
          />
          <span className={ui.hint}>
            The format is detected from the content. Only the first {bytes(PREVIEW_BYTES)} are
            read for the preview.
          </span>
        </div>
        {preview?.format === "csv" ? (
          <div className={ui.fieldGrid}>
            <div className={ui.field}>
              <label htmlFor={ids.delimiter} className={ui.label}>
                Delimiter
              </label>
              <select
                id={ids.delimiter}
                className={ui.select}
                value={csv.delimiter}
                onChange={(event) => changeCsv({ ...csv, delimiter: event.target.value })}
              >
                {DELIMITERS.map(({ value, label }) => (
                  <option key={label} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <div className={ui.field}>
              <label htmlFor={ids.encoding} className={ui.label}>
                Encoding
              </label>
              <select
                id={ids.encoding}
                className={ui.select}
                value={csv.encoding}
                onChange={(event) => changeCsv({ ...csv, encoding: event.target.value as Encoding })}
              >
                {ENCODINGS.map((encoding) => (
                  <option key={encoding} value={encoding}>
                    {encoding}
                  </option>
                ))}
              </select>
            </div>
          </div>
        ) : null}
        {busy === "preview" ? <p className={ui.meta}>Inspecting {file?.name}…</p> : null}
      </section>

      {problem ? <ProblemNotice problem={problem} /> : null}

      {preview ? (
        <>
          <section className={ui.section} aria-labelledby="step-structure">
            <h2 id="step-structure" className={styles.step}>
              2 · Detected structure
            </h2>
            <p className={ui.meta}>
              {preview.format.toUpperCase()} · {preview.fields.length} fields · first{" "}
              {preview.records.length} records shown
            </p>
            <div className={`${ui.tableWrap} ${styles.sample}`}>
              <table className={ui.table}>
                <thead>
                  <tr>
                    {preview.fields.map((field) => (
                      <th key={field} scope="col">
                        {field}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.records.map((record, index) => (
                    // Preview rows have no identity beyond their position.
                    <tr key={index}>
                      {preview.fields.map((field) => (
                        <td key={field} className={ui.mono}>
                          {record[field] ?? ""}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className={ui.section} aria-labelledby="step-mapping">
            <h2 id="step-mapping" className={styles.step}>
              3 · Field mapping
            </h2>
            <p className={ui.body}>
              Which source field holds each part of an event. Case ID, activity and timestamp are
              required.
            </p>
            <div className={ui.fieldGrid}>
              {ROLES.map(({ key, label, required }) => (
                <div key={key} className={ui.field}>
                  <label htmlFor={`${ids.role}-${key}`} className={ui.label}>
                    {label}
                    {required ? "" : " (optional)"}
                  </label>
                  <select
                    id={`${ids.role}-${key}`}
                    className={ui.select}
                    value={mapping[key] ?? ""}
                    onChange={(event) => assign(key, event.target.value)}
                    required={required}
                  >
                    <option value="">{required ? "Choose a field" : "Not mapped"}</option>
                    {preview.fields.map((field) => (
                      <option key={field} value={field}>
                        {field}
                      </option>
                    ))}
                  </select>
                </div>
              ))}
            </div>
            <fieldset className={ui.fieldset}>
              <legend className={ui.label}>Keep as attributes</legend>
              <div className={ui.checks}>
                {preview.fields
                  .filter((field) => !roleFields.has(field))
                  .map((field) => (
                    <label key={field}>
                      <input
                        type="checkbox"
                        checked={mapping.attributes.includes(field)}
                        onChange={(event) => toggleAttribute(field, event.target.checked)}
                      />
                      {field}
                    </label>
                  ))}
              </div>
            </fieldset>
          </section>

          <section className={ui.section} aria-labelledby="step-options">
            <h2 id="step-options" className={styles.step}>
              4 · Import options
            </h2>
            <div className={ui.fieldGrid}>
              <div className={ui.field}>
                <label htmlFor={ids.name} className={ui.label}>
                  Dataset name
                </label>
                <input
                  id={ids.name}
                  className={ui.input}
                  value={datasetName}
                  maxLength={200}
                  required
                  onChange={(event) => setDatasetName(event.target.value)}
                />
                <span className={ui.hint}>Importing an existing name creates a new version</span>
              </div>
              <div className={ui.field}>
                <label htmlFor={ids.tsFormat} className={ui.label}>
                  Timestamp format (optional)
                </label>
                <input
                  id={ids.tsFormat}
                  className={ui.input}
                  value={timestampFormat}
                  placeholder="ISO 8601"
                  onChange={(event) => setTimestampFormat(event.target.value)}
                />
                <span className={ui.hint}>A strftime pattern, e.g. %d/%m/%Y %H:%M</span>
              </div>
              <div className={ui.field}>
                <label htmlFor={ids.zone} className={ui.label}>
                  Default time zone (optional)
                </label>
                <input
                  id={ids.zone}
                  className={ui.input}
                  value={assumeTimezone}
                  placeholder="e.g. Europe/Lisbon"
                  onChange={(event) => setAssumeTimezone(event.target.value)}
                />
                <span className={ui.hint}>
                  Applied to timestamps without an offset; empty rejects them
                </span>
              </div>
            </div>
            <fieldset className={ui.fieldset}>
              <legend className={ui.label}>Invalid records</legend>
              <label className={styles.radio}>
                <input
                  type="radio"
                  name="policy"
                  checked={policy === "strict"}
                  onChange={() => setPolicy("strict")}
                />
                Strict: any invalid record stops the import; nothing is published
              </label>
              <label className={styles.radio}>
                <input
                  type="radio"
                  name="policy"
                  checked={policy === "permissive"}
                  onChange={() => setPolicy("permissive")}
                />
                Permissive: publish valid events; report every invalid record
              </label>
            </fieldset>
          </section>

          <div className={ui.actions}>
            <button type="submit" className={ui.buttonPrimary} disabled={busy !== null}>
              {busy === "upload" ? "Uploading…" : "Start import"}
            </button>
            {file ? (
              <span className={ui.meta}>
                {file.name} · {bytes(file.size)}
              </span>
            ) : null}
          </div>
        </>
      ) : null}
    </form>
  );
}
