"""Allowlisted Snell checks. Keep full logs out of the script result window."""

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from factory import digest, event, git, require, run_dir, store

TRANSIENT = re.compile(r"\b(EAI_AGAIN|ECONNRESET|ETIMEDOUT|ENETUNREACH|ENOTFOUND)\b|failed to download")
SETUP = re.compile(
    r"executable doesn't exist|command not found|no space left|permission denied|target may not be installed|failed to get .* as a dependency",
    re.IGNORECASE,
)
CLIPPY = ["cargo", "clippy", "--workspace", "--all-targets", "--message-format=json"]


class Failed(Exception):
    def __init__(self, category, message):
        self.category = category
        super().__init__(message)


def redact(text):
    text = re.sub(
        r"(?i)(token|password|authorization|secret|api[_-]?key)([=: ]+)[^\n]+", r"\1\2[redacted]", text
    )
    return re.sub(r"https?://[^/\s@]+@", "https://[redacted]@", text)


def classify(label, code, output):
    if code in (124, 126, 127) or SETUP.search(output) or label in ("vite", "baseline"):
        return "setup"
    if TRANSIENT.search(output):
        return "network"
    if label == "npm-ci" and "in sync" not in output:
        return "setup"
    return "code"


def check_environment():
    # Do not pass agent prompts, forge tokens or provider keys to build scripts.
    keys = (
        "HOME",
        "PATH",
        "LANG",
        "LC_ALL",
        "TZ",
        "TMPDIR",
        "CI",
        "RUSTUP_HOME",
        "CARGO_HOME",
        "PLAYWRIGHT_BROWSERS_PATH",
        "DISPLAY",
        "XDG_CACHE_HOME",
    )
    return {name: os.environ[name] for name in keys if name in os.environ}


def execute(label, args, cwd=None, env=None):
    start = time.monotonic()
    with tempfile.NamedTemporaryFile(dir=run_dir(), prefix=label + "-", suffix=".log") as log:
        try:
            proc = subprocess.run(
                args,
                cwd=cwd,
                env=env or check_environment(),
                stdout=log,
                check=False,
                stderr=subprocess.STDOUT,
                timeout=900,
            )
            code = proc.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            code = 124 if isinstance(exc, subprocess.TimeoutExpired) else 127
            log.write(str(exc).encode())
        log.seek(0)
        output = redact(log.read().decode(errors="replace"))
        path = Path(log.name + ".txt")
        path.write_text(output)
    category = classify(label, code, output) if code else "pass"
    checked = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=cwd, text=True).strip()
    event(
        "check",
        check=label,
        version=digest(args),
        sha=checked,
        platform=platform.platform(),
        code=code,
        category=category,
        log=path.name,
        duration=round(time.monotonic() - start, 3),
    )
    return code, category, output, path


def run(label, args, *, cwd=None, env=None, red=None):
    for attempt in range(2):
        code, category, output, path = execute(label, args, cwd, env)
        if category != "network" or attempt or label not in ("npm-ci", "wasm", "assets"):
            break
    if red:
        if category in ("setup", "network"):
            raise Failed(category, f"{label} did not run cleanly; inspect {path}")
        require(code != 0 and red in output, f"Expected assertion not reproduced. Inspect {path}")
    elif code:
        raise Failed(category, f"{label} (exit {code}) log {path}\n{output[-1200:]}")
    return output


def prepare():
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir"))
    local = Path("web/public/models")
    source = common.parent / local
    if not local.exists() and source.is_dir():
        shutil.copytree(source, local)
    run("npm-ci", ["npm", "ci", "--prefer-offline"])
    run("wasm", ["npm", "run", "build:wasm"])
    run("assets", ["npm", "run", "prepare:assets"])


def wait_ready(server, url):
    for _ in range(60):
        if server.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=1):
                return server.poll() is None
        except OSError:
            time.sleep(1)
    return False


@contextmanager
def vite():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    url = "http://127.0.0.1:" + port
    args = [
        "node_modules/.bin/vite",
        "--host",
        "127.0.0.1",
        "--port",
        port,
        "--strictPort",
        "--bypass-lock",
    ]
    with tempfile.NamedTemporaryFile(dir=run_dir(), prefix="vite-", delete=False) as log:
        server = subprocess.Popen(args, env=check_environment(), stdout=log, stderr=subprocess.STDOUT)
        try:
            if not wait_ready(server, url):
                raise Failed("setup", f"Vite did not become ready: {log.name}")
            yield dict(check_environment(), BASE_URL=url, NO_COLOR="1")
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
            log.seek(0)
            cleaned = redact(log.read().decode(errors="replace"))
            Path(log.name).write_text(cleaned)


def warnings(output):
    diagnostics = Counter()
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        row = json.loads(line)
        msg = row.get("message", {})
        if row.get("reason") != "compiler-message" or msg.get("level") != "warning":
            continue
        span = next((s for s in msg["spans"] if s["is_primary"]), {})
        key = (
            span.get("file_name"),
            (msg.get("code") or {}).get("code"),
            msg["message"],
            tuple(t["text"].strip() for t in span.get("text", [])),
        )
        diagnostics[key] += 1
    return diagnostics


def lint(base):
    current = warnings(run("clippy", CLIPPY))
    if not current:
        return
    with tempfile.TemporaryDirectory(dir=store()) as temp:
        tree = str(Path(temp) / "baseline")
        git("worktree", "add", "--detach", "--quiet", tree, base)
        try:
            baseline = warnings(run("baseline", CLIPPY, cwd=tree))
        finally:
            git("worktree", "remove", "--force", tree)
    if current - baseline:
        raise Failed("code", f"New Rust warning: {next(iter(current - baseline))}")


def suite(base, checks, full=False):
    run("diff", ["git", "diff", "--check", base, "HEAD"])
    if checks & {"typecheck", "presets", "e2e"}:
        prepare()
    if "typecheck" in checks:
        run("typecheck", ["npm", "run", "typecheck"])
    if "presets" in checks:
        run("presets", ["npm", "run", "validate:presets"])
    if full:
        lint(base)
    if "rust" in checks:
        run("rust", ["cargo", "test", "--workspace"])
    if "e2e" in checks:
        with vite() as env:
            run("playwright", ["node_modules/.bin/playwright", "test", "--retries=0"], env=env)
