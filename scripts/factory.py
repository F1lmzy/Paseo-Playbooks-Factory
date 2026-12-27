"""Small shared contracts for managerless script steps. No external dependencies."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHA = r"[a-f0-9]{40}"
ID = r"[A-Za-z][A-Za-z0-9_-]{0,39}"
CHECKS = {"typecheck", "presets", "rust", "e2e", "diff"}


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def field(name, default=None):
    value = os.getenv("PLAYBOOK_INPUT_" + name.upper(), default)
    require(value is not None, f"Missing input: {name}")
    return value


def encode(value):
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def emit(outcome=None, summary="", **outputs):
    result = {"outputs": outputs, "summary": summary}
    if outcome:
        result["outcome"] = outcome
    line = encode(result)
    while len(line) >= 3950 and result["summary"]:
        result["summary"] = result["summary"][:-120]
        line = encode(result)
    require(len(line) < 3950, "Step output exceeds Paseo window; shorten evidence")
    print(line)


def git(*args):
    return subprocess.check_output(["git", *args], text=True).rstrip("\n")


def commit(sha):
    require(re.fullmatch(SHA, sha), "Expected a full commit SHA")
    require(git("cat-file", "-t", sha) == "commit", "Not a commit")
    return sha


def ancestor(base, tip="HEAD"):
    git("merge-base", "--is-ancestor", commit(base), tip)


def clean(sha):
    require(
        git("rev-parse", "HEAD") == sha and not git("status", "--porcelain"),
        "Expected unchanged HEAD and clean worktree",
    )
    require(not Path(git("rev-parse", "--git-path", "MERGE_HEAD")).exists(), "Unfinished merge")


def changed(base, tip="HEAD"):
    ancestor(base, tip)
    paths = git("diff", "--no-renames", "--name-only", "-z", base, tip).split("\0")[:-1]
    require(paths, "Empty diff")
    return paths


def allowed(path):
    parts = path.split("/")
    protected = {
        ".git",
        ".paseo",
        ".github",
        ".codegraph",
        ".cargo",
        ".npmrc",
        "codegraph.json",
        "node_modules",
        "dist",
        "target",
        "coverage",
        "playwright-report",
        "test-results",
    }
    require(
        not protected.intersection(parts)
        and not path.startswith("web/public/models/")
        and not path.endswith((".wasm", ".onnx", ".pyc"))
        and not any(p.startswith((".env", "playwright.config.", "tsconfig.")) for p in parts),
        f"Protected or generated path: {path}",
    )
    require(
        not any(p in ("", ".", "..") for p in parts) and not re.search(r"[\\\x00-\x1f*?\[\]]", path),
        "Use exact relative paths",
    )


def validate_diff(base, owned=None):
    paths = changed(base)
    for path in paths:
        allowed(path)
        if path == "package.json":
            before = json.loads(git("show", base + ":package.json"))
            after = json.loads(git("show", "HEAD:package.json"))
            require(before.get("scripts") == after.get("scripts"), "Protected npm check scripts")
        if owned is not None:
            require(path in owned, "Outside approved scope: " + path)
    return paths


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def store():
    root = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")) / "workshop-v2"
    root.mkdir(mode=0o700, exist_ok=True)
    return root


def run_dir():
    run = os.environ.get("PLAYBOOK_RUN_ID", "local")
    require(re.fullmatch(r"[A-Za-z0-9_-]+", run), "Invalid run ID")
    folder = store() / run
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder


def save(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as f:
        f.write(encode(data))
    os.replace(f.name, path)


def persist(data):
    key = digest(data)
    save(store() / key, data)
    return key


def fetch(key):
    require(re.fullmatch("[0-9a-f]{64}", key), "Invalid artifact ID")
    data = json.loads((store() / key).read_text())
    require(key == digest(data), "Artifact changed")
    return data


def event(kind, **details):
    row = dict(
        at=time.time(),
        step=os.getenv("PLAYBOOK_STEP_ID"),
        attempt=os.getenv("PLAYBOOK_ATTEMPT"),
        kind=kind,
        **details,
    )
    with (run_dir() / "events.jsonl").open("a") as f:
        f.write(encode(row) + "\n")


def parse(name, raw):
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise SystemExit(f"Return valid JSON for {name}: {exc}") from None


def strings(values, nonempty=False):
    return (
        isinstance(values, list)
        and (values or not nonempty)
        and all(isinstance(s, str) and s.strip() for s in values)
    )


def records(rows, keys):
    require(isinstance(rows, list), "Expected a list")
    ids = set()
    for row in rows:
        require(
            isinstance(row, dict)
            and all(isinstance(row.get(k), str) and row[k].strip() for k in keys.split()),
            f"Required fields: {keys}",
        )
        require(re.fullmatch(ID, row["id"]) and row["id"] not in ids, "Duplicate or invalid ID")
        ids.add(row["id"])
    return ids
