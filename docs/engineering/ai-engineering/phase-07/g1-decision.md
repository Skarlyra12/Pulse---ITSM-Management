# Phase 07: the owner's decision at the design gate

## G1: approved (owner, 2026-12-29)

The owner approved the [design package](design-package.md): **all thirteen decisions D1 to D13 as recommended,
with option (a) for D13,** with seven semantic guardrails and with instructions for the execution. The package had
been corrected after its independent review (2 blockers, 7 majors and the smaller points) before it was put to the
owner. The closure of Phase 06 is merged (pull request #21, merge commit `81bfa9b`), and the phase branch
`phase-07/organizational-sla-intelligence` contains it. The next owner gate is G2.

### The decision, as the owner gave it

> PHASE 07 — DESIGN APPROVED
>
> Approve all thirteen decisions, D1–D13, including option (a) for D13.
>
> Proceed after verifying the Phase 06 closure merge.
>
> SEMANTIC GUARDRAILS
>
> - Workload counts must not be presented as productivity, utilization or individual performance.
> - Recorded resource returns must not automatically imply rework or inefficiency.
> - Preserve uncertainty in handovers and SLA evaluations.
> - Exclude unknown SLA applicability from the applicable denominator and report it separately.
> - Clearly distinguish pseudonymisation from anonymisation.
> - Protect the pseudonymisation key. Never log or commit it.
> - Public demonstration data must remain synthetic.
>
> EXECUTION
>
> Use the approved seven-task lean strategy. Verify the design review corrections without reopening a full
> architectural review cycle.
>
> Keep sandbox settings and framework permissions unchanged.
>
> Use targeted tests wherever supported. For API work, use existing authorized test commands. Avoid redundant full
> quality gates where equivalent evidence already exists and the workflow permits it.
>
> Preserve the four planned integration gates and the final independent review and security audit.
>
> Trial the benchmark script before the final owner window. Consolidate all necessary owner actions into the two
> approved sittings.
>
> Maintain all release blockers, backlog items and previously accepted architecture decisions.
>
> No new dependencies or scope expansion. No framework maintenance cycle. No Codex, paid APIs or GhostShift work.
>
> Proceed with implementation and deliver one consolidated G2 report.

### The thirteen decisions

| # | Decided |
| --- | --- |
| D1 | The scope of the roadmap, unchanged, and the reading of the three exit criteria ([roadmap](../../../roadmap.md), Phase 07) |
| D2 | A handover is counted over steps, and only between places whose resource the log fixes; a step without a resource is counted and never skipped; the result states two bounds ([ADR-0047](../../../adr/0047-organisational-measures-over-steps-and-recorded-places.md)) |
| D3 | A return is a step by a resource, a later step by another recorded resource and a later step by the first again, at three different instants. Returns over chosen activities are not built (TB-50) |
| D4 | **Workload is steps and cases per resource, as totals.** Workload over time and resource-activity profiles are not built (TB-48) |
| D5 | **The networks are tables,** with a matrix for a result of at most 12 resources. No drawing (TB-49) |
| D6 | Pseudonymisation by the API, for the whole deployment, with a keyed code per dataset, a new secret that only the API service is given, and one new read ([ADR-0048](../../../adr/0048-resource-names-pseudonymised-by-the-api.md)). Which value the public demo runs with is decided in Phase 10 |
| D7 | The SLA rule document and its verdicts; the value on the start event decides whether a rule applies ([ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md)) |
| D8 | **Wall-clock time in UTC only.** A case without a recorded end is breached only when its own later events lie beyond the limit, and open otherwise. Business calendars are not built (TB-51) |
| D9 | One module with two computations on the sixth leased job, nine tables in one additive migration, seventeen operations, eight settings, two new reads in Event Log Management, no new dependency ([ADR-0050](../../../adr/0050-organisation-and-sla-results-are-two-stored-computations.md)) |
| D10 | The limits, targets and "material" of the [budgets](budgets.md) as initial values; every new list bounded to 1 MiB an answer; every figure of a result opens onto cases and events |
| D11 | Fixtures and hand-written expectations before the engine, by another author than the engine's, and a reference that tries every admissible order |
| D12 | Seven task specifications, four integration gates, two sittings of the owner, one final review by a security audit and an independent review. Opus with high effort for T3 and for the independent review, Sonnet otherwise |
| D13 | **Option (a): every sandbox and permission setting stays as it is.** API work is tested with the commands that already leave the sandbox |

ADR-0047 to ADR-0050 are approved as the basis for implementation. Their status line stays *Proposed* until the
owner accepts them at the end of the phase, as in Phase 06.

### The guardrails, and where each one binds

| Guardrail | Where it binds | Added on approval |
| --- | --- | --- |
| Workload counts are not presented as productivity, utilization or individual performance | ADR-0047, "Workload" and "What is not claimed". [Interface](interface.md), section 3, "Resources": the sentence under every table of resources, and the sentence on the order of a table; section 3, "Never". [Plan](plan.md), AC-20, with a component test of T5 | The sentence now names the three; the page says that a table ordered by a count is ordered by that count and by nothing else; seven words are ruled out about a resource; AC-20 |
| A recorded return does not by itself mean rework or inefficiency | ADR-0047, "Return" and "What is not claimed". Interface, section 3, "Returns": the second paragraph, shown always; "Never". AC-20 | The sentence that a return is a recorded sequence and by itself neither rework nor inefficiency; four words are ruled out for a return on every page; AC-20 |
| Uncertainty is kept in handovers and in SLA evaluations | ADR-0047: the class "order not recorded", the two bounds, least numbers per pair and per resource, "may return". ADR-0049: `undetermined` with its reason, `open`, the range beside the rate. Interface: the bounds on the analysis page, the sentence on least numbers at every figure of handovers, the dataset line. AC-1, AC-2, AC-4, AC-15 | The line of an analysis on the dataset page and the list of cases now show the uncertainty as well, so that no page shows a handover figure without it |
| Unknown SLA applicability is outside the applicable denominator and reported on its own | ADR-0049, "What is evaluated" and "Totals". [Data model](data-and-api.md): `undetermined_attribute`, the check of `sla_result`, `compliance.may_belong`. Interface, section 3, "Counts and denominators" and "Compliance". AC-2. The fixture "two starts at the first instant that differ on the condition" (plan, section 3) | AC-2 now says in words that these cases are in no other count |
| Pseudonymisation is told apart from anonymisation | ADR-0048, "What it does not protect against". Interface, section 1: the notice. The comment beside the setting in the example environment file (T2). The entry of the threat model, written at the closing. AC-21 | The notice says "Pseudonyms are not anonymity"; the three words for anonymity are used for this feature only to say what it is not; AC-21 |
| The key is protected, never logged and never committed | ADR-0048, "The setting". Data model, section 5. [Tasks](tasks/README.md), rule 13. AC-22, which names the task behind each part: T2 (the name with an empty value in the example file; the error that names the variable and never the value; the log captured at startup and during a pseudonymised request), T4 (no key or code in a recorded answer), T6 (none in the benchmark's output), T7 (none in any report), the coordinator (the line of `compose.yaml` without a default; the secret scan before each merge) | AC-22 |
| Public demonstration data stay synthetic | ADR-0013; ADR-0048, where the value of the demo is left to Phase 10; rule 7 of the tasks. **AC-23,** with its owners: every task that adds a data file names it and how it was made (T1 the fixtures, T4 the recorded answers); the coordinator reads the diff of every merge for a data file outside `datasets/synthetic/` and the folder of recorded answers; T7, session A, audits the whole diff | One sentence in ADR-0048: whichever value the demo runs with, it holds the committed synthetic scenarios and nothing else; AC-23 |

### Execution, as the owner set it

| Instruction | How it is kept |
| --- | --- |
| The seven-task lean strategy | [Plan](plan.md), section 1: T1 to T7, with the two agreed places to split |
| The corrections of the design review are verified without a new architectural review | The reviewer that made the findings checked each one against the corrected text, once (2026-12-29): all 22 findings and the nits are corrected. It found seven contradictions that corrections had introduced (N-1 to N-7) and three smaller gaps; all ten were corrected the same day. No second review of the package was commissioned. T7, the final review of the branch, reads the package as approved and does not reopen it |
| Sandbox settings and framework permissions unchanged | D13 (a); plan, section 5; rule 8 of the tasks. No task and no agent asks for a setting |
| Targeted tests wherever supported | The web package: `make test-web` and its lint and type check, in the sandbox (T2's web part, T5). Fixtures: a JSON check (T1) |
| For API work, the existing authorized commands | `make check` and `make test`, each alone, in a turn that the coordinator gives; `make e2e`, `make app-refresh` and `make migration-rehearsal` stay the coordinator's |
| No redundant complete gate where equivalent evidence exists | Plan, section 5, "Equivalent evidence": a complete `make check` that ended 0 on a tree equal, outside `docs/`, to the tree of a gate counts as that gate's. Eight whole-suite runs are planned, all by workers: seven of `make check`, against eleven in the package, and one of `make test` by which T4 yields its recorded answers before its tests can pass. The coordinator repeats none |
| The four integration gates, the independent review and the security audit | Plan, sections 6 and 7: gates A to D with what each shows; T7 unchanged |
| The benchmark script is trialled before the final window | T6 hands over the script and its integration test first. The owner's first sitting ends with the short trial; the full run is in the second |
| All owner actions in the two sittings | Plan, section 6. First: backup, the one edit of `compose.yaml`, `make up`, the short trial. Second: the full benchmark run and one end-to-end run on a pseudonymised deployment. The codebase map and, only with the owner's approval, the overview in `CLAUDE.md` belong to the closing before G2 |
| Release blockers, backlog items and accepted records are maintained | [Design package](design-package.md), section 6: no item is closed or changed by the phase. Four rows are added to the backlog (TB-48 to TB-51). No accepted record is edited |
| No new dependency, no scope expansion | D9; plan, section 9. NetworkX is not added |
| No framework maintenance cycle; no Codex, paid API or GhostShift work | Plan, section 9. Every review is by the Claude independent reviewer and security auditor |
| One consolidated G2 report | Plan, section 7 |

### What changed in the package on approval

- The status lines of the package, the roadmap's section and table row for Phase 07, four rows in the index of the
  records, and four rows in the backlog.
- The wording of the pages for the first, second and fifth guardrail, and four acceptance criteria (AC-20 to
  AC-23), which makes twenty-three.
- Sections 5 and 6 of the plan, the tests of every task and section 5 of the budgets, for the execution as the
  owner worded it: fewer complete gates, the script handed over first, and the trial moved into the first sitting.
  The first sitting therefore moves from gate B to after the merge of that script, and the lines of `compose.yaml`
  with it.
- Section 9 of the design package: what was edited at the approval, and what is left for the closing.

No push and no merge without the owner's authorization.
