# Synthetic datasets

Only **generated or hand-written, documented, license-clean** event logs belong here
(CC0-1.0). Never add proprietary, customer or personal data, even anonymised.

| Directory | Content | Origin |
| --- | --- | --- |
| [`itsm-tiny/`](itsm-tiny/) | 4 incidents, 24 events, every expected value documented | Written by hand |
| `itsm-small/` | IT Service Management, 100 cases | `python -m pulse.synthetic --scenario itsm --cases 100 --seed 20261214` |
| `o2c-small/` | Order-to-Cash, 100 cases | same, `--scenario o2c` |
| `onboarding-small/` | Employee Onboarding, 100 cases | same, `--scenario onboarding` |
| `itsm-noisy/` | `itsm-small` with labelled changes of order (Phase 06) | same, `--scenario itsm` with `--noisy` |
| `o2c-noisy/` | `o2c-small` with labelled changes of order | same, `--scenario o2c` with `--noisy` |
| `onboarding-noisy/` | `onboarding-small` with labelled changes of order | same, `--scenario onboarding` with `--noisy` |
| `reference-models/` | The reference model of each scenario, with a note of the code behind it | Written by hand |

Each generated directory holds `events.csv`, `events.json`, `events.xes` (the same
events in the same order) and `manifest.json`: generator version, seed, file checksums,
the mapping to use, and the expected properties, computed independently of the import
code. A test regenerates every dataset and compares checksums, so the generator stays
deterministic.

`temporal-truth.json` (Phase 04) is what the simulation did, recorded while it ran: when
each case began and ended, whether it finished, every execution it ran with a start and a
complete and how long it took, and how often each activity ran. It is never derived from
the written events, nor by the analytics engine it is checked against
(`tests/unit/test_analytics_engine.py`). `observe_until` cuts a generated log at an
extraction horizon, giving right-censored cases whose truth is known.

| Directory | Content | Origin |
| --- | --- | --- |
| [`dfg-fixtures/`](dfg-fixtures/README.md) | Directly-follows graphs calculated by hand (Phase 02) | Written by hand |
| [`analytics-fixtures/`](analytics-fixtures/README.md) | Temporal metrics calculated by hand (Phase 04) | Written by hand |
| [`variant-fixtures/`](variant-fixtures/README.md) | Variant groupings, comparisons and clusters calculated by hand (Phase 05) | Written by hand |
| [`conformance-fixtures/`](conformance-fixtures/README.md) | Reference models, event logs and refused documents for conformance, calculated by hand (Phase 06) | Written by hand |
| [`organization-fixtures/`](organization-fixtures/README.md) | Event logs for handovers, working together, workload and returns, calculated by hand (Phase 07) | Written by hand |
| [`sla-fixtures/`](sla-fixtures/README.md) | Event logs, SLA rules and refused rule documents, calculated by hand (Phase 07) | Written by hand |

A noisy folder holds the same 100 cases as its clean folder, some of them changed: each case
with probability 0.2 (`skip`, `swap`, `repeat` or `insert` of a whole execution), and a few
planted changes so that every kind of case occurs. `change-labels.json` says what was done:
`position` is the number of the execution in the unchanged case, from 1; for a swap it is the
first of the two, and for an insert the one the new step follows. A label is not a verdict. A
noisy folder has no `temporal-truth.json`; its verdicts, `conformance-truth.json`, are written
by hand and never generated (`pulse.synthetic.noise`).

Larger tiers (benchmarks) are generated on demand into the git-ignored
`datasets/generated/`; see `scripts/benchmark_ingestion.py`.

Method and rationale: [synthetic dataset strategy](../../docs/architecture/synthetic-dataset-strategy.md).
