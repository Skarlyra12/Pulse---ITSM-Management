# Synthetic dataset strategy

Pulse needs event logs to develop, test and demonstrate against. It must not use
proprietary or personal corporate data. Synthetic data generated from a known model does
something real data cannot: **it comes with ground truth**, so tests can assert exact
expected results instead of "looks plausible".

Phase 00 defined the strategy. Phase 01 built the seeded generators for the three
scenarios (`python -m pulse.synthetic`), the hand-written `itsm-tiny` fixture and the
committed `*-small` datasets; see [`datasets/synthetic/`](../../datasets/synthetic/README.md).
Phase 02 added the first ground truth for discovery: hand-calculated directly-follows
graphs (`datasets/synthetic/dfg-fixtures`), each scenario's generating model declared
as the transitions its code permits (`pulse.synthetic.generating_models`), and a
high-cardinality stress scenario. Phase 06 added change labels, hand verdicts and reference
models for conformance checking.

## Goals

1. **Correctness oracle.** For every committed dataset, the generating model and every
   injected deviation are known, so discovery, conformance and analytics results can be
   checked exactly.
2. **Determinism.** The same generator version, parameters and seed produce byte-identical
   files.
3. **Realism where it matters.** Plausible structure (choices, loops, parallelism), skewed
   variant frequencies, working-hour arrivals, heavy-tailed durations and a resource
   model, so performance code meets realistic shapes.
4. **License-clean.** Generated entirely by Pulse code. Names are fictional and
   generated. No real organisation, person or record is represented.

## Reference scenarios

Three scenarios from different domains show that the engine is domain-agnostic. They
are also the public demo's content ([roadmap](../roadmap.md),
[ADR-0013](../adr/0013-public-demo-without-accounts.md)). Each process is defined as
code: a process tree with routing probabilities, duration distributions and resource
rules.

| Scenario | Process | Structure exercised | Example deviations injected |
| --- | --- | --- | --- |
| **IT Service Management** | Incident management | Choice (self-service vs escalation), rework loop (reopen), reassignment between groups | Skip *Categorise*; *Resolve* before *Assign*; ping-pong reassignment; SLA breach by delay |
| | Change enablement | Parallel approvals, an optional CAB review | Missing approval; implementation before approval |
| **Order-to-Cash** | Order through payment | Credit check choice, parallel picking and invoicing, partial deliveries, a dunning loop for late payment | Invoice before delivery; skipped credit check; duplicate payment posting |
| **Employee Onboarding** | Hire to productive first day | Parallel provisioning across teams (accounts, access rights, equipment), dependencies between teams, a waiting state for approvals | Equipment before contract signed; access granted before approval; missed provisioning step |

Additional textbook models (sequence-only, pure parallelism, nested loops) are generated
as minimal fixtures for algorithm unit tests.

**What Phase 06 takes from this table (owner, G0, 2026-12-24).** The table is the Phase 00
plan, and the scenarios built since are narrower: incident management, order through
payment, and hire to first working day; change enablement is not built. Conformance
checking in Phase 06 looks at the order of completed activities only
([ADR-0045](../adr/0045-conformance-verdicts-over-admissible-orders.md), proposed). So the
examples that depend on time or on data (an SLA breach by delay, a credit check skipped
for a large amount) are not deviations for it, a reassignment loop is allowed by the
scenario's model, and an example that names a step the scenario does not have (an approval
before access) cannot be injected. The noisy logs of Phase 06 inject changes of order:
a skipped, swapped, repeated or inserted step.

## Generation method

1. **Control flow:** play out the process with a seeded PRNG (Python's `random.Random`;
   the seed is stored in the manifest) to produce clean traces.
2. **Changes** (the noisy datasets, `--noisy`): apply operators (skip, swap, repeat, insert)
   to a case with probability 0.2, from a random stream of their own, so that the clean
   datasets stay byte-identical, and add a few planted changes so that every kind of case
   occurs. Each one is recorded in `change-labels.json`: case, operator, position,
   activities and whether it was planted. A label says what the generator did. It is not a
   verdict: a change can leave a case that the model allows, or one that an unrecorded order
   could explain.
3. **Time:** arrivals follow a non-homogeneous Poisson process shaped by a weekly
   calendar. Activity durations are drawn from log-normal distributions per activity.
   Waiting times arise from resource capacity, not from a random gap.
4. **Resources:** assignment groups with shift calendars and capacity. Resource names come
   from a generated, obviously fictional name list.
5. **Output:** CSV (canonical column names), XES 1849-2016, and later OCEL 2.0, plus a
   manifest.

## The manifest

Every dataset ships with `manifest.json`:

```json
{
  "dataset": "itsm-incident-small",
  "generator": { "name": "pulse-synth", "version": "0.1.0" },
  "seed": 20261213,
  "parameters": { "cases": 1000, "deviation_rates": { "skip": 0.05, "swap": 0.02 } },
  "ground_truth": { "model": "model.ptml", "deviations": "deviations.csv" },
  "files": { "events.csv": "sha256:...", "events.xes": "sha256:..." },
  "license": "CC0-1.0"
}
```

No committed manifest has a `ground_truth` member; the example shows the Phase 00 plan. The
manifests of the three noisy datasets of Phase 06 name their ground truth in three members
of their own: `model`, the scenario's reference model as a document
([ADR-0044](../adr/0044-reference-models-are-declared-block-models.md), proposed);
`change_labels`, the generator's labels with their checksum; and `verdicts`,
`conformance-truth.json`, **written by hand** from the model's text before the engine
existed: conforming, deviating (and whether the case may be incomplete), or undetermined with
its reason. The verdicts, not the labels, are what a conformance result is checked against.
A case that the file does not list is conforming.

The noisy datasets have 100 cases each and no `temporal-truth.json`. Under their scenario's
model, by the hand verdicts:

| Dataset | Changes labelled (of them planted) | Verdicts written | Conforming | Deviating | Undetermined |
| --- | --- | --- | --- | --- | --- |
| `itsm-noisy` | 32 (7) | 48 | 53 | 27 | 20 |
| `o2c-noisy` | 32 (6) | 31 | 72 | 28 | 0 |
| `onboarding-noisy` | 28 (6) | 27 | 75 | 25 | 0 |

Only the ITSM log has steps of different activities that share an instant, so the class
"undetermined because of the order" is shown on ITSM only. The reference models are in
`datasets/synthetic/reference-models/`. Beside the noisy logs, 92 hand fixtures
(`conformance-fixtures/`: 15 logs and 77 model documents) hold expected values worked out by
hand.

## Size tiers and what is committed

| Tier | Size | Purpose | Committed? |
| --- | --- | --- | --- |
| `tiny` | 5–20 cases | Hand-verifiable fixtures. Expected results are written by hand in the test, not computed. The first ones are written by hand in Phase 01, before the generator exists | Yes |
| `small` | ~1,000 cases, ~10k events | Integration tests and the demo workspace | Yes |
| `medium` | ~100k cases, ~1M events | Performance benchmarks | No, generated by a make target |
| `large` | ~10M events | Scalability checks | No, generated on demand |

Committed datasets live under `datasets/synthetic/<name>/`. Generated tiers go to
`datasets/generated/`, which is git-ignored. CI regenerates the committed tiers and compares checksums, which keeps
the generator deterministic.

## How the datasets test correctness

- **Containment (Phase 02):** every directly-follows pair, start and end observed in a
  generated log must be permitted by the scenario's generating model. Containment, never
  equality: a finite sample need not show every permitted pair.
- **Rediscovery (with a future miner):** discovering a model from a *noise-free* log must
  yield the generating model (process tree equivalence), with a fitness of exactly 1.
- **Deviation detection (Phase 06):** on each noisy log, conformance must call deviating
  exactly the cases that the hand verdicts call deviating, mark as "may be incomplete"
  exactly those they mark so, and call undetermined exactly those they call undetermined,
  each with the same reason; every other case with a completed activity must be conforming.
  A hand verdict never gives a computational limit as a reason, so none may occur. Any extra or missing case fails the test. A case is not
  expected to be flagged because the generator changed it: not every change is a violation
  (owner, G0, 2026-12-24).
- **Metric checks:** throughput and waiting times are recomputed independently, in plain
  Python over the `tiny` tier, and compared with the Polars implementation.
- **Statistical checks:** generated distributions are compared with their parameters
  (for example a Kolmogorov–Smirnov test at a fixed seed), so the generator itself is
  tested.

## Public benchmark logs

Public research logs (for example the BPI Challenge collection) are valuable for
benchmarking. Each carries its own license and originates from real organisations. Pulse
treats them as **optional, never committed, downloaded by the user** after a
per-dataset license review documented in an ADR. They are never required for tests or
CI.
