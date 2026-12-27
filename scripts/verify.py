"""Check only committed inputs. A green receipt binds a task, base, run and SHA."""

import json
import os

from checks import Failed, suite
from factory import (
    CHECKS,
    clean,
    emit,
    event,
    fetch,
    field,
    git,
    parse,
    persist,
    records,
    require,
    strings,
    validate_diff,
)
from repro import regression
from weave import check


def evidence(task, sha):
    report = parse("report", field("report"))
    require(report["commit"] == sha and strings(report["risks"]), "Wrong commit or missing risks")
    results = report["results"]
    ids = records(results, "id evidence")
    required = {a["id"] for a in task["acceptance"]} if task else {"request"}
    require(ids == required, "Missing or unapproved acceptance evidence")
    return persist(report)


def verify():
    sha = git("rev-parse", "HEAD")
    clean(sha)
    base = field("base")
    packet = field("packet", "none")
    task = fetch(packet) if packet != "none" else None
    manifest = field("manifest", "none")
    repro = field("repro", "none")
    if task:
        require(
            git("rev-list", "--parents", "-1", sha) == f"{sha} {base}",
            "Worker must return one atomic commit on its assigned base",
        )
    if manifest != "none" or git("branch", "--show-current").startswith("playbooks/workshop-plan-"):
        check()
    scope = task["owned_paths"] if task else None
    if manifest != "none":
        scope = [p for t in json.loads(field("plan")) for p in t["owned_paths"]]
    validate_diff(base, scope)
    report = evidence(task, sha)
    if repro != "none":
        regression(fetch(repro), base)
        event("green", fixture=repro, sha=sha)
    checks = set(task["verification"]) if task else CHECKS
    require(checks <= CHECKS and checks - {"diff"}, "Invalid check IDs")
    suite(base, checks, full=not task)
    clean(sha)
    data = {
        "base": base,
        "commit": sha,
        "packet": packet,
        "report": report,
        "manifest": manifest,
        "repro": repro,
        "checks": sorted(checks),
        "run": os.environ["PLAYBOOK_RUN_ID"],
    }
    receipt = persist(data)
    event("verified", **data, receipt=receipt)
    emit("ok", verified=sha, receipt=receipt)


if __name__ == "__main__":
    try:
        verify()
    except Failed as exc:
        event("failure", category=exc.category)
        if exc.category != "code":
            raise SystemExit(str(exc).splitlines()[0])
        emit("failed", str(exc)[:1450], verified="none", receipt="none")
