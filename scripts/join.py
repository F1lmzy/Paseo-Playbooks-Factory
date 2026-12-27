#!/usr/bin/env python3
"""Merge worker commits in plan order or verify the complete join before push."""
import json
import os
import re
import subprocess
import sys


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def worker_commits(results):
    if not isinstance(results, list) or not results:
        sys.exit("Expected at least one worker result")
    commits = []
    for result in results:
        sha = result.get("output_commit", "")
        if result.get("outcome") != "completed" or not re.fullmatch("[a-f0-9]{40}", sha):
            sys.exit(f"Missing completed worker commit: {result}")
        git("cat-file", "-e", sha + "^{commit}")
        commits.append(sha)
    return commits


def merge(commits):
    base = os.environ["PLAYBOOK_INPUT_BASE"]
    git("merge-base", "--is-ancestor", base, "HEAD")
    if git("status", "--porcelain"):
        sys.exit("Expected clean integration worktree")
    for sha in commits:
        git("merge-base", "--is-ancestor", base, sha)
    for index, sha in enumerate(commits):
        result = subprocess.run(["git", "merge", "--no-ff", "--no-edit", sha], stdout=sys.stderr)
        if result.returncode:
            if not git("ls-files", "-u"):
                sys.exit("Merge failed without resolvable conflicts")
            git("merge", "--abort")
            return " ".join(commits[index:])
    return "none"


if __name__ == "__main__":
    workers = worker_commits(json.loads(os.environ["PLAYBOOK_INPUT_RESULTS"]))
    if sys.argv[1:] == ["--check"]:
        for commit in workers:
            try:
                git("merge-base", "--is-ancestor", commit, "HEAD")
            except subprocess.CalledProcessError:
                sys.exit(f"Missing worker commit: merge {commit} into HEAD")
    elif git("branch", "--show-current").startswith("playbooks/workshop-plan-"):
        print(json.dumps({"outputs": {"remaining": merge(workers)}}))
    else:
        sys.exit("Refusing to merge outside the factory worktree")
