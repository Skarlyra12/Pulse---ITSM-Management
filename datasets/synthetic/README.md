# Synthetic datasets

Only **generated or hand-written, documented, license-clean** event logs belong here
(CC0-1.0). Never add proprietary, customer or personal data, even anonymised.

| Directory | Content | Origin |
| --- | --- | --- |
| [`itsm-tiny/`](itsm-tiny/) | 4 incidents, 24 events, every expected value documented | Written by hand |
| `itsm-small/` | IT Service Management, 100 cases | `python -m pulse.synthetic --scenario itsm --cases 100 --seed 20261214` |
| `o2c-small/` | Order-to-Cash, 100 cases | same, `--scenario o2c` |
| `onboarding-small/` | Employee Onboarding, 100 cases | same, `--scenario onboarding` |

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

Larger tiers (benchmarks) are generated on demand into the git-ignored
`datasets/generated/`; see `scripts/benchmark_ingestion.py`.

Method and rationale: [synthetic dataset strategy](../../docs/architecture/synthetic-dataset-strategy.md).
