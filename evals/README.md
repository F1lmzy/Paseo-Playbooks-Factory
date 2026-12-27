# Controlled evaluation

From the factory checkout, run the plumbing controls:

```sh
python3 evals/run.py | python3 evals/compare.py
```

This runs three small Python tasks, three replicates each, on fresh local Git
repositories with deterministic base commits, no configured remote and a
seeded randomized order. One control leaves the faulty source unchanged;
the other uses known reference solutions. **Neither is a model benchmark.**
The grader uses a separate process, checks outputs and input mutation, and
includes a large workload with a timeout. The timeout is a smoke test,
not a latency benchmark or proof of complexity. Public fixtures are not
secret holdouts. Do not compare speed across different machines.

## Real trials

Supply a trusted executable adapter for the target environment:

```sh
python3 evals/run.py --adapter /absolute/path/to/local-driver --trials 3 \
  --variants baseline v2 single > /tmp/workshop-trials.jsonl
python3 evals/compare.py < /tmp/workshop-trials.jsonl
```

The adapter starts in the isolated fixture repository. Read one JSON object
from stdin with `request`, `base` and `variant`. Edit `solution.py` in place.
Return one JSON object on stdout with available `tokens`, `cost`, `rounds`,
`first_pass`, `model`, `version`, `prompt_hash`. Exit nonzero on failure.
Start a fresh session each time. The runner does not install providers, map
variant names to models, or launch a production playbook. Use adapters for
the frozen cde8173 workflow, V2 and a single-agent baseline with publication
disabled and checks adapted to the fixture language. A Snell pilot needs
project-specific fixtures and an independent behavioral grader.

Run the **entire harness** in a disposable, restricted environment without
production credentials or push access. A temporary directory and Python
isolated mode do not sandbox candidate code. Keep any private holdout grader
on a separate trusted host. Capture all trials, including failures, and
retain the seed, policy revisions, tools, models and budget. Compare matched
trials only. Costs include failed attempts when reported; missing measurements
are not treated as zero.

Before collecting results, choose the required correctness and security cases,
review rubric, acceptable regression limits and meaningful cost/time margin.
For a prompt ablation, vary only the prompt. For retrieval, compare the same
workflow with CodeGraph and targeted native reads. Blind human graders to
the variant. Reject regressions on mandatory checks regardless of averages.
Three trials check the harness; they cannot establish general superiority.
Use the retrospective playbook to propose one change and require a separate
human-reviewed PR after evaluation.
