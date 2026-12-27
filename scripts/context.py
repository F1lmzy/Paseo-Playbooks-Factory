#!/usr/bin/env python3
"""Worktree-local CodeGraph preflight and measured targeted discovery."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

from factory import (
    ROOT,
    clean,
    digest,
    emit,
    event,
    field,
    git,
    parse,
    require,
    strings,
)

VERSION = "1.6.7"


def graph(*args):
    return subprocess.run(
        ["codegraph", *args],
        check=True,
        timeout=120,
        capture_output=True,
        text=True,
        env={**os.environ, "CODEGRAPH_TELEMETRY": "0"},
    ).stdout


def refresh(query=None):
    started = time.monotonic()
    here = Path.cwd()
    reason, source = "", ""
    # Script env does not propagate to an agent's separate shell. Link only
    # isolated worktrees to their owning run, never the shared checkout.
    private = Path(git("rev-parse", "--absolute-git-dir"))
    if private != Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")):
        owner = private / "workshop-run"
        if not query and "PLAYBOOK_RUN_ID" in os.environ:
            owner.write_text(os.environ["PLAYBOOK_RUN_ID"])
        elif owner.exists():
            os.environ.setdefault("PLAYBOOK_RUN_ID", owner.read_text())
    try:
        if here != Path(git("rev-parse", "--show-toplevel")) or (here / ".codegraph").is_symlink():
            raise ValueError("unsafe index root")
        sensitive = git(
            "ls-files",
            "-co",
            "--exclude-standard",
            "--",
            ".env",
            "**/.env",
            ".env.local",
            "**/.env.local",
            "*.pem",
            "*.key",
            "credentials.json",
            "**/credentials.json",
        )
        if sensitive:
            raise ValueError("potential secrets in index scope")
        if graph("--version").strip() != VERSION:
            raise ValueError("unsupported version")
        if not (here / ".codegraph").exists():
            graph("init", "-y", "--local-only", str(here))
        graph("sync", "-q", str(here))
        status = json.loads(graph("status", "--strict", "--json", str(here)))
        if (
            status["projectPath"] != str(here)
            or status["indexPath"] != str(here / ".codegraph")
            or status["worktreeMismatch"]
            or status["index"]["state"] != "complete"
            or any(status["pendingChanges"].values())
        ):
            raise ValueError("stale or foreign index")
        if query:
            source = graph("explore", "-p", str(here), "--max-files", "4", "--", query)
            if not source.strip():
                source = ""
                raise ValueError("no results")
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        reason = type(exc).__name__
        if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            reason = str(exc)[:80]
    event(
        "explore" if query else "index",
        version=VERSION,
        sha=git("rev-parse", "HEAD"),
        worktree=digest(str(here)),
        fallback=reason,
        chars=len(source),
        elapsed_ms=round((time.monotonic() - started) * 1000),
    )
    return source or (
        f"Use targeted source reads: {reason}" if reason else f"CodeGraph {VERSION} ready"
    )


def packet():
    # A stale, malformed or oversized brief loops back to the explorer with
    # feedback instead of failing the run.
    try:
        data = parse("brief", field("brief"))
        require(
            isinstance(data, dict) and data.get("revision") == field("base"), "Wrong context revision"
        )
        for key in ("evidence", "invariants", "unknowns", "verification"):
            require(strings(data.get(key), key in ("evidence", "verification")), "Missing " + key)
        require(len(field("brief")) <= 4500, "Shorten context packet to 4500 characters")
    except SystemExit as exc:
        emit("verbose", str(exc))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(refresh(" ".join(sys.argv[1:])))
    elif os.getenv("PLAYBOOK_INPUT_BRIEF"):
        packet()
    else:
        sha = git("rev-parse", "HEAD")
        clean(sha)
        policy = [
            *ROOT.glob("roles/*/instructions.md"),
            *ROOT.glob("*.yaml"),
            ROOT / "defaults/main.yaml",
        ]
        event("start", base=sha, policy=digest([p.read_text() for p in sorted(policy)]))
        emit(base=sha, graph=refresh())
