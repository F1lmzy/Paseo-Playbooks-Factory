# Workshop software factory V2

Install this directory (including executable bits and the nested `.gitignore`, not
its Git history) at `.paseo/plugins/playbooks/` on the target project's main
branch. These playbooks target **Snell**. The verification commands are not a
generic test autodetector. Start **one** parent run per request.

| Entry | Use it for | Policy |
| --- | --- | --- |
| `workshop-plan` | Features, uncertain or risky changes | Explore → validate graph → human plan approval → verified waves → delivery |
| `workshop-task` | One known change | Copy/docs fast path or standard inline plan; no separate exploration agent |
| `bug-repro` | A reported defect | Investigate → independently reproduce → freeze → fix → rerun |
| `workshop-research` | Feasibility or ambiguous requirements | Read-only analysis, no shipping |
| `workshop-retrospective` | Sanitized observations and controlled comparisons | Read-only proposal and human decision, no automated policy edits |

Task intake is a conservative keyword heuristic, not authorization. A high-risk
match stops before implementation and tells you to start `workshop-plan`.
Choose that entry directly for sensitive work. **All shipping paths retain
full verification, independent review and human-controlled PR merge**, including
fast tasks. No playbook approves a PR, pushes to main or auto-merges.

## Deployment and trust boundary

1. Use managerless Paseo Playbooks with repeated fan-out, step routing, script
   inputs and list outputs. Tested offline with Paseo CLI 0.21.1 and plugin
   0.218.11. Recheck the models in `defaults/main.yaml` and `scripts/route.py`
   against the destination provider catalog. Quota holds wait.
2. Use local isolated worktrees sharing one Git common directory. Install Git,
   Bash, Python 3.10+, Node/npm, Rust with wasm32, wasm-bindgen, Clippy, the
   locked browser dependencies, Playwright Chromium and the local depth model.
   Publication needs Git identity, origin access and authenticated `gh` for
   the same repository. Worktree branch prefixes must match the playbook IDs.
3. Provision CodeGraph **1.6.7** on the daemon and agent PATH. The wrapper uses
   the verified CLI, not an assumed MCP name. If providers also use MCP,
   register `codegraph serve --mcp` per worktree, never pinned to main.
   Keep secrets out of checkouts. Review root `codegraph.json` exclusions
   (e.g. `{"exclude":["**/.env*","**/*.pem","**/*.key","web/public/models/","**/target/","**/dist/"]}`)
   and do not override ignores to index other checkouts.
4. Use trusted repositories only. Run workers without forge credentials, restrict
   write access to runner code, logs and grading assets, and scope publication
   credentials separately. Tool requests escalate; read-only roles and diff
   checks are **not an OS sandbox**. Project scripts run on the daemon and
   execute candidate code. Same-user agents could alter local files or Git
   metadata. Receipts detect mismatches; they are not signed attestations.
   Enforce protected main, mandatory human approval, independent trusted CI
   on the merge candidate and preferably a merge queue outside this factory.

## How delivery works

The feature architect returns a JSON array per
`roles/architect/instructions.md`. Inspect the actual objectives, exact file
ownership, non-goals, dependencies and acceptance IDs before approving.
Revise returns feedback to the architect. Do not launch workers manually.

- `scripts/plan.py` rejects cycles, invalid checks, missing dependencies,
  duplicate IDs and protected paths. `schedule.py` dispatches ready disjoint
  tasks in plan order, up to the minimum of 3, CPU count and
  `WORKSHOP_MAX_ACTIVE`. Each wave starts at the previous integrated tip,
  including all verified prerequisites. Overlapping file edits serialize.
  This is a wave barrier, not distributed scheduling. Use explicit dependencies
  for required ordering and separate quiet hosts for performance measurements.
- Each worker gets only its packet. It must return one clean commit with
  acceptance evidence. Approved checks are `typecheck`, `presets`, `rust` and
  `e2e`; `git diff --check` is automatic. No model-supplied command is run.
  The worker gate verifies scope, commit parent and tests before snapshot.
  A failed, missing, duplicate or mismatched worker cannot complete the join.
- The parent merges in plan order. On conflict it aborts just that merge and
  passes the remaining SHAs to a stronger agent. The checkpoint records the
  merged SHA, outputs and receipt for each worker. Final integration stays
  inside the union of approved paths. Git ancestry alone cannot prove behavior;
  review the final tree against each criterion.
- Bug runs require one new Rust integration test under `tests/` or a single
  Playwright `.spec.ts` test under `tests/` or `e2e/`. Use a unique name and
  assertion marker. Setup failures, no tests and unexpected passes do not count
  as red. The gate pins the failing commit and blob, then reruns the same named
  test before the full suite. Other repro formats require a runner extension.
- Final verification reinstalls locked dependencies, builds WASM and assets,
  checks TypeScript and presets, compares Clippy warnings to a disposable
  baseline when needed, runs Rust and Playwright on a private Vite port,
  and rechecks the committed tree. No cross-candidate test-result cache.
  Protected paths include factory/CI, generated output, selected tool configs
  and root npm scripts. Change these through a separate trusted PR.
- Independent review sees the request and acceptance criteria, not the
  implementer's assessment. A structured pass must match the verified SHA.
  Publication rechecks the evidence and worker ancestry, fetches main, refuses
  a changed base and opens or reuses one PR for the delivery branch.

## Context, diagnostics and recovery

Run from the target repository root:

```sh
python3 .paseo/plugins/playbooks/scripts/context.py 'symbol or structural question'
python3 .paseo/plugins/playbooks/scripts/metrics.py RUN_ID
```

CodeGraph uses a separate local index, sync and strict status before discovery.
A missing, stale or foreign index falls back to targeted source reads. Confirm
the result against source. The skill registry is `skills/catalog.json`.
Selection and model routing are recorded, not proof of actual tool usage.

Private local records live in `$(git rev-parse --git-common-dir)/workshop-v2/`.
Each run gets events, check logs and, for features, a resumable manifest.
The SHA-256 filenames beside the run directories are JSON packets, reports,
receipts, manifests and review artifacts. Check summaries point to logs.
Treat these as sensitive even with best-effort redaction. Retain them while
runs can resume; apply your host's retention policy afterward. Do not share
raw logs with the retrospective agent.

Each worker and delivery block has three implementation rounds. A code failure
returns a diagnostic; review repairs and third attempts use stronger reasoning.
Setup failures stop, with one bounded retry for selected network-bound steps.
Fix infrastructure before restarting verification. Replace failed children
through Paseo; retry interrupted joins/checkpoints on their original inputs.
Restart publication only on the unchanged reviewed branch. If main, the
approved plan or the captured base changed, start a fresh run. A stale,
malformed or oversized context brief, an invalid plan and a rejected
reproduction loop back to their producing agent with feedback (bounded);
an ended run cannot be restarted when its branch was never pushed: start a
fresh run instead.

## Version pinning of script gates

Entry scripts use V2-specific names (`context.py`, `anchor.sh`, `cycle.sh`,
`check.sh`, `record.sh`, `weave.py`, `ship.sh`, `plan.py`, `schedule.py`,
`route.py`, `review.py`, `repro.py`). Paseo prefers a run worktree's copy of a
script over the workspace checkout's, and a worktree is created from the
project's committed base. A stale same-named script committed on that base
would otherwise silently replace a V2 gate (the observed failure mixed a V2
definition with old committed `verify.sh`/`publish.sh`). Unique names make that
mix impossible: a missing script fails loudly, never silently old. Commit the
V2 factory to the project's base when convenient; until then the workspace
checkout supplies every script.

## Local validation

From this factory checkout, run `bash tests/factory.sh`. It uses temporary
Git repositories, a local bare remote, fake build tools and a stub forge.
No model calls, external services or real PRs. To also exercise the installed
plugin loader and state machine, make TypeScript, Zod 4 and YAML resolvable by
Node (use `NODE_PATH` if needed), set `PLAYBOOKS_PLUGIN` to the absolute
plugin checkout containing `server/loader.ts`, and rerun the same command.
The simulation uses synthetic agent reports, not a live daemon.

Refer to [evals/README.md](evals/README.md) for randomized trials. Pilot on
an isolated Snell test remote before rollout. The offline suite cannot verify
provider access, real Snell behaviors, production costs or branch protection.
