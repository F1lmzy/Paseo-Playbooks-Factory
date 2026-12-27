#!/usr/bin/env python3
"""Schedule disjoint ready tasks on the last integrated, verified worker stack."""

import json
import os

from factory import (
    ancestor,
    clean,
    commit,
    digest,
    emit,
    event,
    fetch,
    field,
    git,
    parse,
    persist,
    require,
    run_dir,
    save,
    validate_diff,
)
from plan import validate


def ready(tasks, done, limit):
    batch, paths = [], set()
    for task in tasks:
        if task["id"] in done or not set(task["depends_on"]) <= done:
            continue
        if paths.intersection(task["owned_paths"]):
            continue
        batch.append({"id": task["id"], "packet": persist(task)})
        paths.update(task["owned_paths"])
        if len(batch) == limit:
            break
    require(batch, "No ready tasks")
    return batch


def state():
    base = field("base")
    tasks = validate(parse("plan", field("plan")))
    path = run_dir() / "manifest.json"
    initial = {"base": base, "plan": digest(tasks), "tip": base, "done": {}}
    data = json.loads(path.read_text()) if path.exists() else initial
    require(
        data["base"] == base and data["plan"] == initial["plan"],
        "Approved plan or base changed; start a new run",
    )
    return tasks, path, data


def schedule():
    tasks, path, data = state()
    clean(data["tip"])
    if not data.get("batch"):
        cap = min(3, os.cpu_count() or 1, int(os.getenv("WORKSHOP_MAX_ACTIVE", "3")))
        require(cap > 0, "Invalid concurrency")
        data["batch"] = ready(tasks, data["done"].keys(), cap)
        save(path, data)
    emit(batch=data["batch"], wave_base=data["tip"])


def validate_results(batch, results, base):
    require(isinstance(results, list) and len(results) == len(batch), "Missing worker results")
    require(
        all(isinstance(r, dict) and r.get("runId") and "key" in r for r in results),
        "Missing worker identity",
    )
    by_id = {r["key"]: r for r in results}
    require(set(by_id) == {job["id"] for job in batch}, "Unexpected or duplicate worker ID")
    commits = {}
    for job in batch:
        result = by_id[job["id"]]
        require(result["outcome"] == "completed", "Incomplete worker")
        sha = commit(result["output_commit"])
        require(sha not in commits.values(), "Duplicate worker commit")
        ancestor(base, sha)
        receipt = fetch(result["output_receipt"])
        task = fetch(job["packet"])
        require(
            task["id"] == job["id"] and sorted(task["verification"]) == receipt["checks"],
            "Wrong task or checks",
        )
        require(
            receipt["commit"] == sha
            and receipt["base"] == base
            and receipt["packet"] == job["packet"]
            and receipt["run"] == result["runId"],
            "Wrong worker verification receipt",
        )
        commits[job["id"]] = sha
    return commits


def checkpoint():
    tasks, path, data = state()
    tip = git("rev-parse", "HEAD")
    clean(tip)
    results = parse("results", field("results"))
    # A repeated completion after losing the script result is harmless.
    if data.get("last") != digest(results):
        commits = validate_results(data["batch"], results, data["tip"])
        for sha in commits.values():
            ancestor(sha)
        owned = {p for t in tasks if t["id"] in commits for p in t["owned_paths"]}
        validate_diff(data["tip"], owned)
        require(not set(commits).intersection(data["done"]), "Already completed worker")
        data["done"].update(commits)
        data["waves"] = data.get("waves", []) + [results]
        data.update(tip=tip, last=digest(results), batch=[])
        save(path, data)
        event("wave", tip=tip, tasks=list(commits))
    require(tip == data["tip"], "Integration tip changed")
    complete = set(data["done"]) == {t["id"] for t in tasks}
    emit("done" if complete else "more", manifest=persist(data))


if __name__ == "__main__":
    if os.environ["PLAYBOOK_STEP_ID"].split(".")[-1] == "checkpoint":
        checkpoint()
    else:
        schedule()
