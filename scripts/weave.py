#!/usr/bin/env python3
"""Verify the exact approved batch before touching the integration branch."""

import subprocess
import sys

from factory import (
    ancestor,
    clean,
    digest,
    emit,
    fetch,
    field,
    git,
    parse,
    require,
)
from schedule import validate_results


def check():
    manifest = fetch(field("manifest"))
    require(manifest["base"] == field("base"), "Wrong feature base")
    tasks = parse("plan", field("plan"))
    require(
        digest(tasks) == manifest["plan"] and {t["id"] for t in tasks} == set(manifest["done"]),
        "Missing worker commit or wrong approved plan",
    )
    for task, sha in manifest["done"].items():
        if subprocess.call(["git", "merge-base", "--is-ancestor", sha, "HEAD"]):
            sys.exit(f"Missing worker commit: {task} {sha}")
    ancestor(manifest["tip"])
    require(not manifest["batch"] and manifest["done"], "Incomplete integration")


def merge():
    require(
        git("branch", "--show-current").startswith("playbooks/workshop-plan-"),
        "Refusing to merge outside the factory worktree",
    )
    base = field("wave_base")
    ancestor(base)
    clean(git("rev-parse", "HEAD"))
    commits = validate_results(parse("batch", field("batch")), parse("results", field("results")), base)
    shas = list(commits.values())
    for index, sha in enumerate(shas):
        result = subprocess.run(
            ["git", "merge", "--no-ff", "--no-edit", sha], stdout=sys.stderr, check=False
        )
        if result.returncode:
            require(git("ls-files", "-u"), "Merge failed without resolvable conflicts")
            git("merge", "--abort")
            return " ".join(shas[index:])
    return "none"


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check()
    else:
        remaining = merge()
        emit("merged" if remaining == "none" else "conflict", remaining=remaining)
