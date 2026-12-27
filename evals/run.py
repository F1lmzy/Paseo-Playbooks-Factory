"""Randomized paired trials. Adapters edit a fresh local checkout, never publish."""

import argparse
import hashlib
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FIXTURES = Path(__file__).with_name("tasks.json")
# Plumbing controls only. These are NOT outputs from any model.
CONTROL = {
    "bounds": "def clamp(x, low, high): return min(high, max(low, x))",
    "chunks": "def chunks(values, size): return [values[i:i+size] for i in range(0,len(values),size)]",
    "unique": "def unique(values): return list(dict.fromkeys(values))",
}
GRADER = """
import copy, json, runpy, sys
fn = runpy.run_path("solution.py")[sys.argv[1]]
for args, expected in json.load(sys.stdin):
    inputs = copy.deepcopy(args)
    if fn(*inputs) != expected or inputs != args:
        sys.exit(1)
"""
ENV = {
    "PATH": os.environ["PATH"],
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_DATE": "2025-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2025-01-01T00:00:00Z",
}


def execute(folder, *args, payload=None, timeout=10):
    result = subprocess.run(
        args,
        cwd=folder,
        input=payload,
        env=dict(ENV, HOME=str(folder.parent)),
        timeout=timeout,
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def grade(folder, task):
    name = task["base"].split("(")[0].split()[1]
    cases = list(task["cases"])
    if task["id"] == "unique":
        values = list(map(str, range(50000)))
        cases.append([[values], values])
    execute(
        folder, sys.executable, "-I", "-B", "-c", GRADER, name, payload=json.dumps(cases), timeout=3
    )


def attempt(folder, task, variant, adapter):
    folder.mkdir()
    source = folder / "solution.py"
    source.write_text(task["base"])
    execute(folder, "git", "init", "-q", "-b", "main")
    execute(folder, "git", "add", "solution.py")
    execute(
        folder,
        "git",
        "-c",
        "user.name=Eval",
        "-c",
        "user.email=eval@example.invalid",
        "commit",
        "-qm",
        "Frozen fixture",
    )
    base = execute(folder, "git", "rev-parse", "HEAD")
    row = {"task": task["id"], "base": base, "variant": variant, "passed": False}
    start = time.monotonic()
    try:
        if adapter:
            payload = json.dumps({"request": task["request"], "base": base, "variant": variant})
            metrics = json.loads(execute(folder, adapter, payload=payload, timeout=1800))
            for key in ("tokens", "cost", "rounds", "first_pass", "model", "version", "prompt_hash"):
                if key in metrics:
                    row[key] = metrics[key]
        elif variant == "reference":
            source.write_text(CONTROL[task["id"]] + "\n")
        row["candidate"] = hashlib.sha256(source.read_bytes()).hexdigest()
        grade(folder, task)
        row["passed"] = True
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        row["failure"] = type(exc).__name__
    row["seconds"] = round(time.monotonic() - start, 4)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--adapter", type=Path, help="Trusted local evaluation driver, no publication")
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--variants", nargs="+", default=["baseline", "v2", "single"])
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    variants = args.variants if args.adapter else ["unchanged", "reference"]
    tasks = json.loads(FIXTURES.read_text())
    suite = hashlib.sha256(FIXTURES.read_bytes()).hexdigest()
    runs = list(itertools.product(tasks, variants, range(args.trials)))
    random.Random(args.seed).shuffle(runs)
    for task, variant, trial in runs:
        with tempfile.TemporaryDirectory() as tmp:
            row = attempt(Path(tmp) / "repo", task, variant, args.adapter and args.adapter.resolve())
        row.update(trial=trial, seed=args.seed, suite=suite, controls_only=not args.adapter)
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
