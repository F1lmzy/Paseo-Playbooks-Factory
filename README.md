# Workshop software factory

Start **Workshop Feature Factory** (`workshop-plan`) once with a `feature`.
Do not launch one Workshop Task per slice. Separate runs have no shared parent.
Use `workshop-task` for one standalone task or `bug-repro` for a report that
needs a failing regression test first.

## Feature workflow

1. The parent captures its base commit and explores the feature. The architect
   partitions it into independent tracks and a final integration checklist.
   **Approve the plan in Paseo** or select **Revise plan** with feedback.
   Revisions return to the same approval step. No worker starts before approval.
2. After approval, Paseo fans out to isolated `workshop-worker` runs, at most three active per
   parent. Each starts at the captured commit, executes dependent slices in
   order, runs focused checks, and returns its clean commit SHA. No worker PRs.
3. The parent waits for **all** workers. It merges the reported commits in
   plan order into its own worktree. On conflict it aborts only that merge
   and sends the conflicting and remaining SHAs to the integration agent.
   The agent resolves them, finishes dependent work, and commits.
4. All entry points use the same hidden `workshop-delivery` block. It verifies
   the complete tree, then a read-only adversarial reviewer checks the full
   diff. A failed check or blocking review returns feedback to implementation,
   not to planning or fan-out. Three implementation rounds total; exhaustion
   fails the run rather than opening a loop-limit approval gate.
5. Publication checks the verified SHA, clean tree, nonempty diff, delivery
   branch and (for features) ancestry of **every** worker commit. It pushes
   only the delivery branch and opens or reuses one open PR targeting `main`.
   The run returns `pr_url`. **Human review and merge happen on the PR.**
   No playbook approves, auto-merges, or pushes to main. Require approving
   reviews in the repository's main branch rules to enforce this externally.

## Operation and recovery

- Install these files on the configured base (`origin/main` for isolated runs)
  before starting a new run. Existing runs and independent worktrees are not
  retroactively joined. Prefer a new workspace if the original checkout is
  being edited: Paseo checks it for changes during isolated runs.
- Requires Paseo Playbooks with managerless runs, fan-out and list outputs,
  local worktrees sharing the same Git object store, configured role tiers,
  Git identity, origin push access and authenticated `gh` for the same repo.
  Verification needs Bash, Python 3, Node/npm, Rust with wasm32, wasm-bindgen,
  Clippy, curl and Playwright Chromium. It installs locked dependencies,
  rebuilds WASM/assets, typechecks, validates presets, runs Clippy, Rust tests
  and Playwright on a private Vite port. Supply the local depth model if needed.
- Failed, canceled or missing workers fail the join; no partial PR. Check the
  failed step and restart from the relevant stage after fixing the cause.
  For publication failures retry publish on the unchanged verified branch.
  Quota holds can still wait; infrastructure failures are not approvals.
- Smoke test from the repository root:
  `bash .paseo/plugins/playbooks/tests/factory.sh`. Uses a temporary local
  Git remote and a stub forge. No models, network or real PRs.
