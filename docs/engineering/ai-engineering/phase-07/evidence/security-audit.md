# Review: Phase 07, Session A, security audit

The report of the security auditor of T7, as handed over on 2026-12-30, before it saw any other finding. The
coordinator changed one thing: a line that named the worktree's path on the owner's machine is left out; every
path below is relative to the repository.

- Reviewer: security-auditor
- Range: `81bfa9b8317e0bf36c59926593b1945e742abf09..04a61796fafd8f1eda6ea48068d63624417ee8f4`. Spec: `docs/engineering/ai-engineering/phase-07/tasks/t7-final-review.md`
- Base note: local `main` is stale (`8709b0d`, Phase 03), so `git diff main...04a6179` would also show Phases 04 to 06. I audited against `origin/main` (`81bfa9b`).
- Verdict: **approve with findings.** S-1 should be fixed in the fix round.
- No secret or credential found by the method under "Not checked". No dependency, lockfile, container-image or CI change.

## Findings

### S-1: The rule reader's memory grows with the square of the body, against ADR-0049 and threat model B13 (major)
- Location: `apps/api/src/pulse/modules/organization/engine/rule.py:254`, in `_first_repetition`.
- Scenario: for every list it walks, the function builds one JSON Pointer string per item before it looks at any of them. The pointer grows by two characters per nesting level.
  - A body `"["*d + "0,"*w + "0" + "]"*d` is valid JSON, so it reaches this scan before the shape rules refuse it.
  - About `w` strings of about `2d` characters are alive at once.
  - At the default limit of 16,384 bytes (`d = w = 4096`) that is about 34 MB per request.
  - At the permitted ceiling of 262,144 bytes (`config.py:156`, `d = w = 65536`) it is about 8.6 GB. One `POST /api/v1/sla-rules` would then exhaust the API process.
  - At 65,536 bytes it is already about 0.5 GB.
- These figures are arithmetic on the code, not measured.
- Exposure: demo mode refuses the import. In local mode there is no account, and nothing caps concurrent imports.
- Rule:
  - `docs/adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md:70`: "Nothing is built from it that grows faster than its bytes."
  - `docs/security/threat-model.md:314` repeats the sentence as a control.
  - The depth test (`apps/api/tests/unit/test_sla_rule.py:358-365`) nests without width, so it does not see this.
  - ADR-0049 is still *Proposed* but binds the phase. It contradicts a design-gate decision, so tell the owner. I did not rate it a blocker because the default is bounded.
- What would settle it: build a pointer only when an item is visited, or keep the path as a linked parent chain and render it only for the answer. Add a test with a deep and wide body at the ceiling that bounds peak memory. Failing that, correct both sentences and lower the ceiling.

### S-2: A case ID can reach the web server's log (nit)
- Location: `apps/web/src/app/organization/[id]/case/page.tsx:79-81` with `apps/web/src/lib/api.ts:137,142`.
- Scenario: the case page reads `.../cases?case_id=<ID>` on the server. On a 5xx or a failed fetch, `apiGet` logs the whole path, query included.
- Rule: rule 7 of the phase tasks (no case ID in a log line). The B13 row on case IDs speaks of the API's access log and a proxy, not this log. The conformance case page already had the same pattern.
- What would settle it: log the path without its query in `apiGet`, or name this log in the B13 row.

### S-3: Pseudonyms can stand on a page without the notice when one list fails (nit)
- Location: `apps/web/src/components/organization/PagedRows.tsx:41-43` returns before `above`. See also `apps/web/src/app/organization/[id]/resources/[number]/page.tsx:62,74`.
- Scenario: the resource's title shows its label. If the pairs list then fails, `PseudonymNotice` is never rendered. By inference, the analysis page does the same if the resources list fails while the matrix loads.
- Rule: ADR-0048, "Every page that shows a resource ... says".
- What would settle it: render the notice outside the list component on those pages.

### S-4: The walk captures the log but does not search it for resource names (nit)
- Location: `apps/api/tests/integration/test_resource_names.py:461-468`.
- Scenario: only `KEY not in logged` is asserted. A future read that logged a name at DEBUG would pass this test.
- What would settle it: also assert that no recorded name is in `logged`. I found no such log line in the code.

### S-5: The gate table's AC-21 row is out of date (nit)
- Location: `docs/engineering/ai-engineering/phase-07/evidence/gate-table.md:85` says "Threat model: *pending*, the closing". The entry exists and says it.
- What would settle it: update the row before G2.

## Checked and found sound

**Import of a rule**
- The body limit is wired at `main.py:45-46` to the settings value, and the reader checks the length again (`rule.py:448`).
- The tokeniser and parser are iterative, with no backtracking pattern.
- Refusals carry only rule, limit, count and a pointer through the format's own members (`rule.py:246-268`, `service.py:148-158`).
- A database refusal is re-raised without the statement's values (`service.py:335-344`).

**Requests, deletion and reads**
- The two requests: the SLA body is parsed with `extra="forbid"` and answered with a fixed text (`api.py:581-588`). The event limit holds at the request and in the worker (`service.py:441-450`, `pipeline.py:245-247`).
- Deletion: `FOR UPDATE NOWAIT`, then 409 (`service.py:412-435`).
- Demo mode: I relied on the existing route-enumerating guard test by reading it, not running it.
- The thirteen reads:
  - Cursors are scoped to their parameters and range-checked (`api.py:111-127`, `pagination.py:55-77`).
  - Filters are bound parameters, and resource numbers are checked (`service.py:722-726`).
  - Reads run under the statement timeout, and answers are capped in bytes (`schemas.py:31-45`).
- Resource and pair limits are compared before the work they bound (`network.py:262-268`, `324-368`).
- Attribute names reach SQL as parameters (`event_logs/service.py`, `read_attribute_events`).

**Pseudonymisation**
- One function, which raises and never falls back to the name (`pseudonyms.py:35-51`).
- All existing resource members pass through it: events, model provenance, executions and elapsed pairs. So do all `ResourceRef`s (`organization/schemas.py:86-87`).
- Cursors and web addresses hold numbers, case IDs, times and IDs, never a name or a label.
- List order follows counts and numbers. The one name-ordered tie is documented (`network.py:275`).
- Error texts and job texts hold numbers and limits only (`pipeline.py:77-89`).
- Ingestion rejections and the quality report send no record values.

**The key**
- `SecretStr`, read in only two places (`main.py:70-71`, `pseudonyms.py:47-51`).
- Configuration errors leave out input values (`config.py:230`).
- The API does not start without a key of at least 32 characters (`main.py:62-82`), and the worker does not need it.
- Test keys are put together at run time (`test_resource_names.py:47`, `test_pseudonyms.py:32-33`).
- The benchmark builds its key with `secrets`, gives it only to the one server process and redacts it from output (`benchmark_organization.py:210-229`, `858-861`).

**Words and records**
- The notice, the `.env.example` comment and B13 all say pseudonymisation is not anonymity.
- B13 holds every item of the package's section 4 and ADR-0048, and adds DNS rebinding, code collisions and the default mode. It also says what the walk does not show.
- The shorter notice and `.env.example` point only at the main limits, and `.env.example` refers to B13.

**Default mode**
- The changes to `event_logs`, `discovery` and `analytics` pass the recorded name through unchanged.
- The extra dataset-ID read happens only when pseudonymised.
- The new `resource=label(None)` equals the field's earlier default, and no response uses `exclude_unset`.
- That the answers are byte-for-byte unchanged is inferred from the code.

**Owner's guardrails**
- **AC-21 kept.** Every hit for "anonym" in this feature says what it is not. The other hits are about the demo's visitors or older lines.
- **AC-22 (a) to (g) kept** by reading:
  - `.env.example` holds an empty value.
  - `compose.yaml` has `${PULSE_RESOURCE_PSEUDONYM_KEY:-}`, under `api` only, with no value as default.
  - No recorded answer holds a key or a code.
  - (h), the secret scan, is the coordinator's and is marked pending.
- **AC-23 kept** for what I read. Fixtures lie under `datasets/synthetic/` with invented team names and short case IDs. The recorded answers hold the same kind of values. The two `p07-*.txt` evidence files are outputs about committed synthetic logs, not data files.

**Open items of section 6 (none made worse beyond what is stated)**

| Item | Result |
| --- | --- |
| RB-8 | Grows, and is recorded |
| RB-10 / TB-39 | One more place, as stated. No index or constraint on the resource name (migration lines 252-264) |
| RB-6 | Four new writes under the one guard |
| TB-22 | Met for the new lists |
| TB-47 / EX-2 | A rule is small and read off the event loop at the default. S-1 is the exception at a raised limit. Timing is not measured |
| TB-06 | Grows, and is recorded |
| TB-23 / TB-42 | Raised to 70,000 characters for the new case lists. The entry itself says passage through the server and proxy was not tried |
| TB-31 | More of the same, and recorded |
| TB-33, 34, 43 | Same lock and `COPY` pattern |
| TB-35, TB-45 | Not repeated (`rule.py:356`, `service.py:419`) |
| TB-17, TB-27 | Nothing of security concern seen |
| TB-21, 41, 01, 28, 30, 44 | No change to them seen |

The benchmark placeholders are not reported.

## Not checked
- **No gate, test or `make` target was run**, and no service was started. All behaviour claims come from reading code.
- **`gitleaks` was not run.** I searched the head tree with `git grep` for credential assignments, key and token shapes, home paths and pseudonym codes. I did not search commit by commit, so a secret added and later removed within the range would not be seen.
- **Read-only guard:** it refused several commands for their form (`git -C`, a branch pattern, some quoted patterns, a `git diff -G`). I asked again in permitted forms. The `-G` diff search was replaced by the head-tree search above.
- **Handoff reports:** not read, as instructed. So whether each handoff carries its AC-21 and AC-23 lines is not checked. It can be checked now that these findings are written.
- **Not read line by line:** `engine/sla.py`, `engine/invariants.py`, `jobs.py`, `tasks.py`, `models.py`, most web components and most new tests. I also did not read the text of ADR-0047, ADR-0050, ADR-0009, ADR-0012 or ADR-0013, or `license-compliance.md` (no dependency changed).
- **No web or advisory search**, for the same reason.

`git status --short` printed nothing (clean tree).
