# Pulse final readiness: Personal AI Engineering Framework v0.1

Final integration and project-readiness pass after EP-05, on 2026-12-18, on the local branch
`engineering/phase-00-bootstrap`. "Personal AI Engineering Framework" is the neutral working
name of this independent personal initiative; it is not associated with any company,
commercial organisation or AI provider. Scope: Pulse only. GhostShift and other repositories
were not touched.

Nothing was pushed, merged, or changed on GitHub, in Orca's gates, or in user or machine
settings. Every remote and machine change below waits for the owner.

**Update, later on 2026-12-18.** The owner approved three actions. Two are done: the `main`
ruleset is active (section 3) and the cleanup is finished (section 6). The third, starting
the full stack for the end-to-end tests, applies after the owner merges PR #10. The final
architectural review of PR #10 is in [phase-04-review.md](phase-04-review.md). Still nothing
was pushed or merged, and no Orca gate, credential, or user or machine setting was changed.

**Review 04 decision (2026-12-18).** The owner accepted the review as CONDITIONAL GO, with
the dispositions in [phase-04-review.md](phase-04-review.md#owner-decision-2026-12-18).
They are recorded after the merge (step 6 of section 4). Phase 04.1 Hardening follows the
framework integration as the first full cycle under framework v0.1, and Phase 05 waits for
its acceptance.

| Objective | State |
| --- | --- |
| 1. Repository review | `main` and PR #10 unchanged; the package holds only engineering scope; one gating blocker: the owner's decision on PR #10 |
| 2. Secret scanning | gitleaks 8.30.1, checksum-verified and kept in the git-ignored `dist/`: **0 findings** in the working tree and in every ref's history; the global credential issue is documented (AER-26) |
| 3. Branch protection | Ruleset **active** since 2026-12-18 (id 29894527, [main-ruleset.json](main-ruleset.json)); required status checks wait for CI to run again ([main-ruleset-required-checks.json](main-ruleset-required-checks.json)) |
| 4. Phase 04 integration | PR #10 is ready for the owner's decision; the post-merge rebuild is specified ([spec](spec-final-integration.txt)) and waits for the merge |
| 5. Environment readiness | Four owner-only configuration items, with exact steps; Codex deferred |
| 6. Cleanup | **Done 2026-12-18:** 15 worktrees removed, 1 kept (uncommitted change; its cleanup deferred by the owner, not an integration blocker), all 16 branches unchanged; 121 MB of re-downloadable scratch removed; about 2.5 GB freed in total |
| 7. Handover | This report, [framework v0.1](../../framework/README.md), [future phases](../future-phases.md), [pull request content](integration-pr.md) |

## 1. Repository review

**State after `git fetch origin`.**

- `main` is at `8709b0d`, the same as `origin/main`.
- Pull request #10 (Phase 04, `phase-04/performance-analytics`) is open, not a draft, and
  `MERGEABLE`. Its head is `8620d0c`, unchanged since 2026-12-15. It is 13 commits and 130
  files ahead of `main`.
- `main` is an ancestor of `8620d0c`, so merging the pull request yields exactly the tree at
  `8620d0c`.
- GitHub reports the merge state as `UNSTABLE` because of its checks. All five CI jobs ended
  with zero steps executed:

  | CI job | Conclusion |
  | --- | --- |
  | API · lint, types, tests | `FAILURE` |
  | Contracts · OpenAPI, TypeScript and notices in sync | `FAILURE` |
  | Web · lint, types, build | `FAILURE` |
  | Secrets · gitleaks over full history | `FAILURE` |
  | End-to-end · full stack with Playwright | `SKIPPED` |

  The annotation on the failed jobs reads "The job was not started because your account is
  locked due to a billing issue" (EX-1). These are not test results.

**Local evidence for Phase 04.**

- The pull request records these results on `8620d0c`:
  - `make check`: 390 API tests at 95% coverage, and 145 web tests.
  - 33 end-to-end tests, with axe reporting 0 violations.
  - `npm run build`, actionlint and gitleaks all pass.
  - A fresh-clone run.
- EP-05 merged Phase 04 into the framework package in a temporary worktree (`75dea3c`).
  `make check` passed there: 390 API tests and 152 web tests.

**The package.** `ep05/integration-package` is 34 commits ahead of `main`, 3 of them merges.
It differs from the engineering branch by exactly one file, the EP-04 test. Its changes
against `main`:

| Path | Files | What |
| --- | --- | --- |
| `.claude/` | 7 | Role definitions, shared rules, project permission policy |
| `AGENTS.md`, `.gitignore`, `Makefile` | 3 | Agent entry point; ignore agent scratch; `agents-check` target, first step of `make check` |
| `scripts/` | 6 | Guards, checker, fault-injection test, routing, knowledge routing |
| `docs/adr/` | 5 | ADR-0033 to ADR-0037 |
| `docs/engineering/` | 110 | Engineering documentation, benchmarks EP-01 to EP-05, framework kit |
| `docs/CODEBASE_MAP.md` | 1 | The EP-03.2 refresh (conflicts with Phase 04; resolved by the validated procedure) |
| `layout.worker.test.ts` (in `apps/web/src/lib/`) | 1 | The EP-04 tests (7 tests; the only product-tree file, and test-only) |

No product source, contract, migration, dependency, CI workflow, container or Compose file
changes. The four Dependabot branches on the remote are outside this work and untouched.

**Integration blockers.**

1. **The owner's decision on PR #10 (gating).** Review 04, then the merge itself. Agents
   cannot merge: `gh pr merge` is denied.
2. **ADR numbering (conditional).** If review 04 adds ADR-0033 or above, the package's
   ADRs are renumbered before integration (AER-12). The spec's precondition checks this.
3. **The codebase map conflict (known).** It is the only conflict, and the EP-05 procedure
   resolves it.
4. **No remote CI (EX-1).** This is not a blocker, but local gates are the only evidence.
5. **`main` was unprotected (AER-01).** Resolved on 2026-12-18: the ruleset is active
   (section 3).

## 2. Secret scanning

**Availability.** gitleaks was not installed: it is not on `PATH` or under Homebrew's
prefix. CI runs `ghcr.io/gitleaks/gitleaks:v8.30.1 git /repo --redact`, so the same version
was taken from its official distribution channel, the project's GitHub releases:

| Step | Result |
| --- | --- |
| Download | `gitleaks_8.30.1_darwin_arm64.tar.gz` and `gitleaks_8.30.1_checksums.txt` |
| Integrity | SHA-256 `b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5` matches the published checksum |
| Placement | Unpacked into `dist/ep06/gitleaks-bin/` (git-ignored); `gitleaks version` prints 8.30.1 |

This involved no Homebrew install, no `PATH` change and no new project dependency. The
checksum list comes from the same release, so it proves integrity, not independent
authenticity. A permanent install is a machine change; it is left to the owner.

**Scans** (`--redact`; JSON reports kept under `dist/ep06/`, not committed, because
gitleaks reports carry author metadata):

| Scope | Command | Coverage | Findings |
| --- | --- | --- | --- |
| Working tree | `gitleaks dir .` with a config that extends the defaults and skips `node_modules`, `.venv`, `.next`, `dist/`, caches | 5.36 MB of the 6.16 MB tracked. The rest is `uv.lock`, `package-lock.json` and a `.webm` recording, which gitleaks' default allowlist skips. There are no untracked files outside the ignore rules | **0** |
| Every ref's history | `gitleaks git . --log-opts="--all"` | 95 refs: local, worker, delivery, remote-tracking, Dependabot. 101 commits scanned, exactly the non-merge commits that add text lines (162 non-merge commits; 61 add none) | **0** |

There were no findings, so nothing needed redacting.

**The global credential issue (AER-26; security assessment S-03).** The GitHub CLI is signed
in with an OAuth token stored in the macOS keychain. Its scopes are `gist`, `read:org`,
`repo` and `workflow`:

- It covers every repository the account can reach, not only Pulse.
- git pushes go through the same account.
- Every agent session on the machine runs with it.

S-03 found that `gh auth status --show-token` would print it. That flag, any `-…t` cluster,
and `gh auth token` are denied. The sandbox hides `~/.config/gh`. The token has never been
printed in this work, and this report shows only its masked prefix and scopes.

Owner-only remediation, in order of value:

1. **Protect `main`** (section 3). This contains what the token can do to this repository.
2. **Drop unneeded scopes:** `gh auth refresh -h github.com --remove-scopes gist`. Remove
   `workflow` as well if CI files are edited only by hand.
3. **If the token is ever exposed:** revoke the GitHub CLI's authorisation in GitHub's
   settings (Applications, Authorized OAuth Apps), then sign in again with
   `gh auth login`.
4. **Optional:** separate the agents' credential from the owner's, for example with a
   fine-grained token limited to this repository. This changes authentication, so it is
   the owner's decision.

## 3. Branch protection

**Before 2026-12-18:** `main` was not protected (`protected: false`) and the repository had
no rulesets. The rulesets endpoint answered with an empty list, not a plan error, so
rulesets are available for this public repository. The repository allows merge, squash and
rebase; auto-merge is off.

**Applied on 2026-12-18, with the owner's approval.** The coordinator ran the `POST` below
once, after confirming that the repository still had no rulesets.

| Check | Result |
| --- | --- |
| Ruleset | "Protect main", id 29894527, `enforcement: active`, target `~DEFAULT_BRANCH` |
| Bypass | `bypass_actors: []`; `current_user_can_bypass: never` |
| `GET rules/branches/main` | `deletion`, `non_fast_forward`, `pull_request` (`required_approving_review_count: 0`, `allowed_merge_methods: ["merge"]`), all from ruleset 29894527 |
| `GET branches/main` | `protected: true` |

GitHub added one parameter the file did not send:
`require_extra_approval_for_unattributed_changes: true`. Per GitHub's documentation, it adds
one approval to pull requests that Copilot opens without a human collaborator, and it "has
no effect if the ruleset requires zero approvals". It was left at GitHub's default.

**Future requirement: required status checks.** Once GitHub lifts the billing lock (EX-1)
and CI has passed on `main`, the owner replaces the ruleset's rules with
[`main-ruleset-required-checks.json`](main-ruleset-required-checks.json). It keeps the three
rules and adds the five CI jobs as required checks, all reported by GitHub Actions
(`integration_id` 15368): API, Contracts, Web, End-to-end and Secrets. Until then, the local
gates in [future-phases.md](../future-phases.md#g2-delivery-evidence) are the only evidence.

```sh
gh api --method PUT repos/{owner}/{repo}/rulesets/29894527 --input docs/engineering/ai-engineering/readiness/main-ruleset-required-checks.json
gh api repos/{owner}/{repo}/rules/branches/main      # verify: adds required_status_checks
```

**Prepared:** [`main-ruleset.json`](main-ruleset.json), checked against GitHub's REST
documentation for repository rulesets. It targets the default branch and contains three
rules:

| Rule | Effect |
| --- | --- |
| `pull_request` | Changes reach `main` only through a pull request. Zero required approvals, because a sole owner cannot approve their own pull request. Merge commits only (`allowed_merge_methods: ["merge"]`), so the commit ids the reports cite stay on `main` |
| `non_fast_forward` | Blocks force pushes |
| `deletion` | Blocks deleting `main` |

The ruleset has no bypass actors, so the owner goes through pull requests too. That is what
prevents unintended direct changes, including from agents that run with the owner's token.
Required status checks are left out on purpose: a required check must pass before a merge,
and while the account's Actions are locked (EX-1) no job starts. When the lock is lifted, add
a `required_status_checks` rule naming the CI jobs.

Commands, run by the owner in the repository checkout (`gh` fills in `{owner}/{repo}`):

```sh
gh api --method POST repos/{owner}/{repo}/rulesets --input docs/engineering/ai-engineering/readiness/main-ruleset.json
gh api repos/{owner}/{repo}/rules/branches/main      # verify: lists deletion, non_fast_forward, pull_request
gh api --method DELETE repos/{owner}/{repo}/rulesets/<id>   # rollback
```

## 4. Phase 04 integration

**PR #10 is ready for the owner's decision at head `8620d0c`.** The evidence is in section 1.
Recommended merge method: create a merge commit, as for PRs #1 to #8.

**After the owner merges it,** in this order:

1. **The coordinator checks the merge.** It runs `git fetch origin` and confirms that
   `8620d0c` is an ancestor of `origin/main` and that `main` has no ADR numbered 0033 or
   above. If it does, it stops and renumbers.
2. **A QA worker rebuilds the package** in a new temporary worktree based on the package,
   following [spec-final-integration.txt](spec-final-integration.txt). The worktree starts
   from the package so the session runs under the project policy.
   - Merge the updated `main`.
   - Keep Phase 04's codebase map, then re-apply the six EP-03.2 details and the provenance
     with the [EP-05 script](../benchmarks/ep05/kit/reapply_map_details.py), with
     `mapped_commit` set to the merge commit.
   - Add ADR-0033 to ADR-0037 to the ADR index.
   - Validate the map with `map-status` and `validate_map.py`.
   - Run the gates: `check_agent_config.py`, `make check`, `npm run build`, and, if the
     owner approves the full stack, `make up` and `make e2e`.
3. **The coordinator scans the result** with gitleaks over `origin/main..<tip>` and every
   ref, and runs the report-hygiene search.
4. **The coordinator prepares the pull request.** It names the branch
   `integration/personal-ai-engineering-framework` and fills the
   [pull request content](integration-pr.md) with the results.
5. **The owner pushes and opens the pull request.** Agents never push. After the final
   review, the owner merges it with a merge commit.
6. **The coordinator records the review 04 decision** on a local branch,
   `review/phase-04-acceptance`, stacked on the integration branch. It contains only
   documentation:
   - the corrected traceability claims in `README.md` and the threat model;
   - ADR-0028 to ADR-0032 accepted, each with the review's qualifications;
   - ADR-0028's known limitation;
   - a new technical backlog, with the two corrections that are mandatory before Phase 05,
     the deferred drill-downs and the 13 smaller findings;
   - Phase 04.1 and the Phase 05 gate in the roadmap.

   `make check` runs on it. The owner pushes it as its own pull request after the
   integration pull request.

`main` will equal `8620d0c`'s tree after the merge, so the rebuilt integration should match
EP-05's validated `75dea3c` in code. It adds the readiness documents, the ADR index rows and
a new map timestamp. Phase 04's branch is never modified.

## 5. Environment readiness

| Item | Verified today | Owner action |
| --- | --- | --- |
| **AER-23**, uv's Python unreadable in the sandbox | A sandboxed `ls ~/.local/share/uv` still fails (exit 1) | Add `"sandbox": {"filesystem": {"allowRead": ["~/.local/share/uv"]}}` to `~/.claude/settings.json`, merging it into any existing `sandbox` key. The list merges with the project's. Agents cannot write user settings. Check: a new session's sandboxed `make agents-check` passes |
| **AER-09**, user-level rules widen every project | Agents cannot read user settings (by design) | Review `permissions.allow` in `~/.claude/settings.json`. Remove rules not needed across projects, above all interpreter and runner rules (`python`, `node`, `uv run`, `npx`, `bash -c`) |
| **AER-22 / AER-24**, only managed settings outrank a restored policy or `--settings` | No managed settings exist (`/Library/Application Support/ClaudeCode/` is absent) | Optional, machine-wide. See below |
| **Orca gate** `gate_985a29816919` (run `run_7feef066c54c`) | Pending: "EP-00.1: accept the security and governance hardening …" | The architectural review accepted EP-00.1 conditionally. Resolve it in Orca or with `orca orchestration gate-resolve --id gate_985a29816919 --resolution "accepted at the EP-00.1 architectural review"`. Agents never resolve gates |
| **S-07 / AER-07**, Codex reviews not read-only | Not needed | Codex is not required for Pulse. Autonomous Codex stays disabled; S-07 is deferred until a Codex review is actually needed ([ADR-0033](../../../adr/0033-multi-agent-engineering-on-orca.md), [workflow](../workflow.md#independent-review)) |

**Managed settings (AER-22, AER-24).**

The proposal is [`managed-settings.proposed.json`](managed-settings.proposed.json), drawn
from this project's policy. It contains:

- The 24 hard deny rules for commands and home credential files.
- `disableBypassPermissionsMode: "disable"`.
- `sandbox.enabled: true`.

What managed settings do, per Claude Code's documentation:

- They outrank `--settings` and every project file.
- Their deny lists merge with the project's.
- On macOS the file is `/Library/Application Support/ClaudeCode/managed-settings.json`.

Install it only if the owner wants these rules on **every** Claude Code session on this
machine, in every project:

```sh
sudo mkdir -p "/Library/Application Support/ClaudeCode"
sudo cp docs/engineering/ai-engineering/readiness/managed-settings.proposed.json "/Library/Application Support/ClaudeCode/managed-settings.json"
```

Deliberately left out:

- `allowUnsandboxedCommands: false` and `allowManagedDomainsOnly`. With either one set in
  managed settings, Claude Code ignores the repository's `excludedCommands` and `allowRead`,
  which would stop git commits and `make check` from working.
- `allowManagedPermissionRulesOnly`. It discards the project's own allow, ask and deny
  rules.
- `allowManagedHooksOnly`. It discards the project's guards.
- Project-relative path rules. Where `/path` anchors in managed settings is not documented.

To undo it, delete the file. Check it in a new session: `/permissions` should list the
managed deny rules.

## 6. Cleanup

**Worktrees.** These 16 finished worker worktrees (children of this one in Orca) are
recommended for removal:

- `ep00-codex-review`
- `ep001-codex-review`, `ep001-commit-validation`, `ep001-commit-validation-v7`
- `ep01-isolation`, `ep01-r1`, `ep01-r2-arch`, `ep01-r2-eng`, `ep01-r2-rev`
- `ep03-r0-eng`, `ep03-r0-rev`, `ep03-r1-eng`, `ep03-r1-rev`
- `ep04-eng`, `ep04-rev`
- `ep05-integration-tmp`

- **Uncommitted work cannot be read from here.** The sandbox cannot read sibling
  worktrees. `orca worktree rm` without `--force` keeps a worktree that has uncommitted or
  untracked files, so it is the safeguard. The owner can also check first with
  `git -C <path> status --porcelain`.
- **Keep every branch.** Seven of these branches hold commits that no other local or remote
  ref has:
  - the two EP-00.1 commit-validation probes;
  - four EP-01 and EP-03 experiment arms (`ep01-r1`, `ep01-r2-eng`, `ep03-r0-eng`,
    `ep03-r1-eng`);
  - the EP-05 integration check (`75dea3c`, `d35ea3f`).

  The benchmark reports cite most branch tips as evidence. Removing a worktree keeps its
  branch. Do not pass `--delete-branch` or `--force`.
- **Command,** once per worktree (each run asks):
  `orca worktree rm --worktree name:<name>`.

**Scratch in this worktree's `dist/`** (git-ignored):

| Folder | Size | Why it is disposable |
| --- | --- | --- |
| `ep00-negtest`, `ep001`, `ep01`, `ep03`, `ep031` | 1.5 MB | Probe and evaluation scratch; results are committed under `benchmarks/` |
| `ep032` | 120 MB | Embedding experiment wheels and model; re-fetchable with the pinned, hash-checked `benchmarks/ep032/kit/fetch_artifacts.sh`. Its held-out set is committed (SHA-256 `827254be…`, equal to the scratch copy) |
| `ep04`, `ep05` | <0.1 MB | Pilot scratch |
| `ep06` | 28 MB | The gitleaks copy and scan reports. **Keep** until the final integration gates have run |

Nothing in this cleanup is unrecoverable. The local delivery branches (`phase-00` to
`phase-04`) are never touched.

**Result (2026-12-18, with the owner's approval).**

| Item | Outcome |
| --- | --- |
| Worktrees | 15 removed with `orca worktree rm --worktree name:<name>` (no `--force`, no `--delete-branch`); each reported `removed: true`, `branchDeleted: false` |
| `ep001-commit-validation` | **Kept** at the owner's direction. Orca refused it: one modified tracked file, `ep001-commit-probe.txt`. It is intact at `c869251` (Orca lists it; sandboxed `git worktree list` marks it `prunable` only because the sandbox cannot see the folder). Inspection below |
| Branches | All 16 worker branches (`<owner>/ep*`) have the same commit ids before and after |
| Disk | Free space on the data volume went from 37,080,000 to 39,600,000 KB (about 2.4 GB) after the worktree removal, before the scratch deletion |

A blob-level check of the scratch (each file's git object id compared with every object in
every ref) showed that the small folders are not pure duplicates: besides committed copies,
they hold uncommitted working papers (worker specs, settings variants from the negative
tests, mutants, helper scripts). The earlier sentence "results are committed" was too broad,
so only content verified as reproducible or committed was deleted:

| Scratch | Outcome |
| --- | --- |
| `ep032`: `wheels`, `site`, `src`, `model`, `venv`, and the PyPI and Hugging Face metadata files | **Deleted** (about 121 MB). `fetch_artifacts.sh` re-downloads and hash-checks them from the committed `embeddings-lock.json` |
| `ep05` | **Deleted** (its one file is committed) |
| `ep032/venv/.../certifi/cacert.pem` | **Left in place.** pip's public CA bundle (about 0.3 MB, not a secret); the sandbox refuses every operation on `*.pem`. The owner can remove `dist/ep032/venv` |
| `ep00-negtest`, `ep001`, `ep01`, `ep03`, `ep031`, `ep04`, and `ep032`'s `dev`, `heldout`, `results` | **Kept** (about 1.8 MB): unique working papers, not verified as disposable |
| `ep06` | **Kept** until the final integration gates have run |

**Inspection of `ep001-commit-validation` (2026-12-18, at the owner's request).**

The changed file's content cannot be read from the coordinator's session:

- the sandbox hides sibling worktrees from Bash;
- the Read tool refuses paths outside the session's folders
  (`permissions.blockReadsOutsideWorkingDirectories`).

Neither was worked around. What the shared repository shows:

| Evidence | Finding |
| --- | --- |
| The branch | One commit, `c869251` "test: EP-00.1 routine commit probe" (2026-12-17), which adds `ep001-commit-probe.txt` containing `probe 1` |
| The worktree's index | Equal to `c869251` (`git diff --cached HEAD` is empty; the index blob `a54a374` is the committed one), so the change was never staged |
| The worker's task (EP-00.1 V6, `task_6a40540aca5b`) | Step 5 of its spec: change the file to `probe 2`, `git add` it and commit with `-F` |
| The recorded outcome ([validation.md](../validation.md), V6) | "Its second commit failed in the sandbox on `index.lock`": the worker chained `git add … && git status …`, so the add never ran |
| The repeat (V7) | `ep001-commit-validation-v7` committed the same step (`211f202`, file content `probe 2`); that branch is kept |

**Conclusion:** the change is almost certainly the one-line `probe 1` to `probe 2` edit
from V6's failed step 5. It is a superseded test artifact, and V7 already holds the same
content in a commit. The owner can confirm it in a terminal:
`git -C <workspaces>/ep001-commit-validation diff`, expecting `-probe 1` and `+probe 2`.
Discarding it means `orca worktree rm --worktree name:ep001-commit-validation --force`,
which keeps the branch and `c869251`.

**Cleanup deferred (owner, 2026-12-18).** The worktree stays as it is. A worktree whose
uncommitted change has not been verified is never force-removed. The deferral does not
block the integration.

## 7. Handover

- **Framework v0.1.** The kit is in [`docs/engineering/framework/`](../../framework/README.md):
  - roles, orchestration, knowledge routing and governance;
  - handoff contracts, architectural review and evaluation;
  - Cartographer, Unslop and optional retrieval.

  Pulse's instance is in [`docs/engineering/ai-engineering/`](../README.md).
- **Future Pulse phases.** [future-phases.md](../future-phases.md) covers the order of work
  from brief to merge, the commands, and the delivery gates.
- **Final pull request content.** [integration-pr.md](integration-pr.md).
- **Remaining risks.**
  - Open: AER-09, AER-22, AER-23 (the uv part) and AER-26.
  - Controlled with a residual: AER-01 (the ruleset is active; required status checks wait
    for EX-1), AER-24, which only managed settings close, and AER-08 (scan before every
    push).
  - Deferred: AER-07.
  - Accepted: AER-03, AER-10, AER-16, AER-21 and EX-1.

  Details are in the [risk register](../risk-register.md).

**Gates on the commit that adds this report:** see the commit message and the final summary
given to the owner; the evidence for the package is in section 1.
