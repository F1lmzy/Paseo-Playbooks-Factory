"""Summarize local run records without printing prompts, raw failures or code."""

import json
import sys
from collections import Counter

from factory import require, store


def summarize(run_id):
    root = store()
    folder = root / run_id
    require(folder.parent == root and folder.name not in ("", ".", ".."), "Invalid run ID")
    manifest = folder / "manifest.json"
    runs = {run_id}
    if manifest.exists():
        for wave in json.loads(manifest.read_text()).get("waves", []):
            runs.update(result["runId"] for result in wave)
    events = []
    for run in runs:
        require((root / run).parent == root and run not in ("", ".", ".."), "Invalid child ID")
        records = (root / run / "events.jsonl").read_text().splitlines()
        events.extend(json.loads(line) for line in records)
    checks = [e for e in events if e["kind"] == "check"]
    routes = [e for e in events if e["kind"] == "route"]
    queries = [e for e in events if e["kind"] in ("index", "explore")]
    return {
        "runs": len(runs),
        "events": Counter(e["kind"] for e in events),
        "checks": Counter(e["category"] for e in checks),
        "check_seconds": round(sum(e["duration"] for e in checks), 3),
        "routed_models": Counter(e["model"] for e in routes),
        "selected_skills": Counter(s for e in routes for s in e["skills"]),
        "context_ms": sum(e["elapsed_ms"] for e in queries),
        "fallbacks": Counter(e["fallback"] for e in queries if e["fallback"]),
        "review": Counter(e["verdict"] for e in events if e["kind"] == "review"),
    }


if __name__ == "__main__":
    print(json.dumps(summarize(sys.argv[1]), indent=2))
