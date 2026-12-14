# C4 level 1: system context

Who uses Pulse and which external systems it touches. Solid lines exist today. Dashed
lines are planned, with the phase that introduces them.

```mermaid
flowchart TB
    analyst["<b>Process analyst</b><br/>[Person]<br/>Imports event logs, explores process<br/>maps, variants, performance and<br/>conformance"]
    engineer["<b>Engineer / data scientist</b><br/>[Person]<br/>Automates imports and reads results<br/>through the HTTP API"]
    operator["<b>Operator</b><br/>[Person]<br/>Deploys and monitors Pulse"]
    visitor["<b>Demo visitor</b><br/>[Person, anonymous; phase 10]<br/>Explores the synthetic scenarios<br/>read-only, without sign-up"]

    pulse["<b>Pulse</b><br/>[Software system]<br/>Reconstructs how work actually flows<br/>from event logs: discovery, analytics,<br/>variants, conformance, organisational<br/>analysis, simulation"]

    sources["<b>Source systems</b><br/>[External, not integrated]<br/>ITSM, ERP or workflow tools that<br/>export event data as CSV / XES / OCEL"]

    analyst -- "Uses, in a browser<br/>[HTTPS]" --> pulse
    engineer -- "Calls<br/>[HTTPS, JSON, OpenAPI]" --> pulse
    operator -- "Runs, probes health,<br/>reads JSON logs" --> pulse
    visitor -. "Browses the public demo<br/>[HTTPS, read-only]" .-> pulse
    sources -. "Exported files, uploaded by analysts<br/>[CSV, XES; Phase 01]" .-> analyst

    classDef person fill:#1b1a17,color:#f4f2ec,stroke:#1b1a17
    classDef system fill:#f4f2ec,color:#1b1a17,stroke:#1b1a17,stroke-width:2px
    classDef external fill:#ffffff,color:#5f5c55,stroke:#a9a49a,stroke-dasharray:4 3
    class analyst,engineer,operator,visitor person
    class pulse system
    class sources external
```

## Notes

- **Pulse does not connect to source systems.** Users bring exported event logs. That
  keeps credentials for business systems out of Pulse, and it keeps every analysis tied
  to an identifiable, hashed input file
  ([ADR-0012](../adr/0012-deterministic-traceable-analytics.md)).
- **Pulse has no accounts, by design** ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
  Locally, it binds to `127.0.0.1`. The public demo (phase 10) is read-only and holds only
  synthetic scenarios. See the [threat model](../security/threat-model.md).
- **No external AI or analytics services.** All computation happens inside Pulse's
  containers.
