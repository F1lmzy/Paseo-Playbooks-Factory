#!/usr/bin/env python3
"""Require one added integration test, one named assertion failure, then the same test green."""

import re

from checks import Failed, prepare, run, vite
from factory import (
    ancestor,
    clean,
    emit,
    event,
    field,
    git,
    parse,
    persist,
    require,
    validate_diff,
)


def exercise(spec, before):
    path, name, marker = (spec[k] for k in ("path", "name", "marker"))
    require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{5,80}", name), "Use a unique identifier as test name")
    require(re.fullmatch(r"REGRESSION_[A-Z0-9_]{6,80}", marker), "Use a specific assertion marker")
    require(re.fullmatch(r"(?:[\w.-]+/)*(?:tests|e2e)/[\w./-]+", path), "Expected a test path")
    red = marker if before else None
    if path.endswith(".rs"):
        output = run("repro", ["cargo", "test", "--workspace", name, "--", "--exact"], red=red)
        result = "FAILED" if before else "ok"
        require(
            len(re.findall(rf"^test {name} \.\.\. {result}$", output, re.MULTILINE)) == 1,
            "Expected exactly one Rust test result",
        )
        if before:
            require(
                "panicked at" in output and path in output and "1 failed" in output,
                "Not the expected assertion failure",
            )
    else:
        require(path.endswith(".spec.ts"), "Expected .rs or .spec.ts test")
        prepare()
        args = [
            "node_modules/.bin/playwright",
            "test",
            re.escape(path) + "$",
            "--grep",
            name,
            "--reporter=list",
            "--retries=0",
        ]
        with vite() as env:
            output = run("repro", args, env=env, red=red)
        status = "failed" if before else "passed"
        require(
            re.search(rf"\b1 {status}\b", output) and name in output and "Running 1 test " in output,
            "Wrong Playwright result",
        )


def regression(spec, base):
    require(spec["base"] == base, "Reproduction base changed")
    ancestor(spec["red"])
    require(git("rev-parse", "HEAD:" + spec["path"]) == spec["blob"], "Frozen test changed")
    exercise(spec, False)


def capture():
    base = field("base")
    spec = parse("test", field("test"))
    path = spec["path"]
    sha = git("rev-parse", "HEAD")
    clean(sha)
    require(
        validate_diff(base) == [path] and not git("ls-tree", base, "--", path),
        "Reproduction must only add one new test file",
    )
    require(git("ls-tree", "HEAD", "--", path).startswith("100644 blob "), "Expected a regular test")
    source = git("show", "HEAD:" + path)
    require(spec["marker"] in source and spec["name"] in source, "Missing test or assertion marker")
    exercise(spec, True)
    clean(sha)
    spec.update(base=base, red=sha, blob=git("rev-parse", "HEAD:" + path))
    key = persist(spec)
    event("red", sha=sha, fixture=key)
    emit(repro=key)


if __name__ == "__main__":
    try:
        capture()
    except SystemExit as exc:
        emit("rejected", str(exc))
    except Failed as exc:
        if exc.category == "code":
            emit("rejected", str(exc).splitlines()[0])
        else:
            raise
