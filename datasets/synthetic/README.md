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

Larger tiers (benchmarks) are generated on demand into the git-ignored
`datasets/generated/`; see `scripts/benchmark_ingestion.py`.

Method and rationale: [synthetic dataset strategy](../../docs/architecture/synthetic-dataset-strategy.md).
