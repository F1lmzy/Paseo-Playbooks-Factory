#!/usr/bin/env python3
"""Validate the architect's JSON before asking for human approval."""

from graphlib import CycleError, TopologicalSorter

from factory import (
    CHECKS,
    allowed,
    emit,
    encode,
    field,
    parse,
    records,
    require,
    strings,
)


def validate(tasks):
    ids = records(tasks, "id objective risk")
    require(1 <= len(tasks) <= 16, "Plan needs 1–16 tasks")
    acceptance = set()
    for task in tasks:
        require(len(encode(task)) <= 1800, "Shorten task packet to 1800 JSON characters")
        for key in ("depends_on", "owned_paths", "verification", "non_goals", "context"):
            values = task.get(key)
            require(
                strings(values, key in ("owned_paths", "verification"))
                and len(values) == len(set(values)),
                f"Invalid {key}",
            )
        require(set(task["depends_on"]) <= ids, "Unknown dependency")
        require(task["risk"] in ("low", "moderate", "high"), "Unknown risk")
        checks = set(task["verification"])
        require(checks <= CHECKS and checks != {"diff"}, "Choose approved behavioral checks")
        for path in task["owned_paths"]:
            allowed(path)
            if path.endswith(".rs"):
                require("rust" in checks, "Rust edits require rust")
            if path.endswith((".ts", ".tsx", ".js", ".jsx")):
                require(checks & {"typecheck", "e2e"}, "Frontend edits need typecheck or e2e")
        ac = records(task.get("acceptance"), "id behavior")
        require(ac and not ac & acceptance, "Missing or repeated acceptance ID")
        acceptance.update(ac)
    try:
        list(TopologicalSorter({t["id"]: t["depends_on"] for t in tasks}).static_order())
    except CycleError:
        raise SystemExit("Dependency cycle")
    return tasks


if __name__ == "__main__":
    try:
        validate(parse("plan", field("plan")))
    except SystemExit as exc:
        emit("invalid", str(exc))
