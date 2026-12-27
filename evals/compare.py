"""Summarize matched trials. Failed attempts still count towards cost."""

import json
import statistics
import sys
from collections import defaultdict


def compare(rows):
    groups = defaultdict(dict)
    for row in rows:
        key = (row["suite"], row["base"], row["task"], row["trial"], row["controls_only"])
        group = groups[row["variant"]]
        if key in group:
            raise ValueError("duplicate trial")
        group[key] = row
    if len(groups) < 2 or len({frozenset(g) for g in groups.values()}) != 1:
        raise ValueError("need matched trials for at least two variants")
    for name, group in sorted(groups.items()):
        passed = sum(r["passed"] for r in group.values())
        seconds = [r["seconds"] for r in group.values()]
        result = {
            "variant": name,
            "accepted": passed,
            "attempts": len(group),
            "median_seconds": statistics.median(seconds),
            "range_seconds": [min(seconds), max(seconds)],
        }
        for field in ("tokens", "cost", "seconds"):
            if passed and all(field in r for r in group.values()):
                result[field + "_per_accepted"] = sum(r[field] for r in group.values()) / passed
        yield result


if __name__ == "__main__":
    for summary in compare(map(json.loads, sys.stdin)):
        print(json.dumps(summary))
