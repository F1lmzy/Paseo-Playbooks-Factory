"""Exercise script boundaries in disposable repositories, not the user's checkout."""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import checks
import context
import factory
import plan
import review
import route
import schedule
from factory import encode, git
from metrics import summarize

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def task(name, path, *deps):
    return {
        "id": name,
        "owned_paths": [path],
        "depends_on": list(deps),
        "risk": "low",
        "objective": "Change " + path,
        "non_goals": [],
        "context": [],
        "verification": ["rust"],
        "acceptance": [{"id": "ac" + name, "behavior": "prints " + name}],
    }


class Contracts(unittest.TestCase):
    def test_plan(self):
        a, b = task("A", "a"), task("B", "b", "A")
        plan.validate([a, b])
        for bad in [
            {"id": "A"},
            {"depends_on": ["B"]},
            {"depends_on": ["X"]},
            {"verification": ["sh -c true"]},
            {"acceptance": []},
            {"owned_paths": ["../x"]},
            {"owned_paths": [".paseo/file"]},
            {"owned_paths": ["dist/bundle"]},
            {"risk": ""},
        ]:
            with self.subTest(bad=bad), self.assertRaises(SystemExit):
                plan.validate([a, b | bad])
        with self.assertRaises(SystemExit):
            plan.validate([a | {"depends_on": ["B"]}, b])
        with self.assertRaises(SystemExit):
            plan.validate([task("WrongCheck", "web/view.ts")])

    def test_skills_and_review(self):
        self.assertEqual(route.select("fix typo"), [])
        self.assertIn("performance-profiling", route.select("improve latency"))
        with self.assertRaises(SystemExit):
            review.validate(
                {"commit": "s", "evidence": "yes", "verdict": "pass", "findings": [{}]}, "s"
            )
        with self.assertRaises(SystemExit):
            review.validate(
                {"commit": "s", "evidence": "yes", "verdict": "changes_requested", "findings": []}, "s"
            )

    def test_diagnostics(self):
        self.assertEqual(checks.classify("rust", 1, "failed assertion"), "code")
        self.assertEqual(checks.classify("npm-ci", 1, "EAI_AGAIN"), "network")
        self.assertEqual(checks.classify("typecheck", 124, ""), "setup")
        self.assertNotIn("abc", checks.redact("token=abc"))
        warning = {
            "reason": "compiler-message",
            "message": {"level": "warning", "code": {"code": "new"}, "message": "unused", "spans": []},
        }
        first = checks.warnings(encode(warning))
        warning["message"]["code"]["code"] = "old"
        self.assertTrue(first - checks.warnings(encode(warning)))


class Sandbox(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.temp.name)
        git("init", "-q", "-b", "main")
        git("config", "user.name", "Factory")
        git("config", "user.email", "test@example.invalid")
        git("init", "-q", "--bare", "origin.git")
        git("remote", "add", "origin", str(Path.cwd() / "origin.git"))
        Path(".gitignore").write_text("/origin.git\n/node_modules/\n")
        git("add", ".gitignore")
        self.base = self.commit("shared", "base")
        git("push", "-q", "origin", "main")
        self.bin = Path(".git/bin").resolve()
        self.bin.mkdir()
        self.env = dict(
            os.environ,
            PATH=str(self.bin) + ":" + os.environ["PATH"],
            PLAYBOOK_RUN_ID="parent",
            PLAYBOOK_ATTEMPT="1",
        )
        self.stub(
            "gh",
            """
case "$*" in
 'auth status') ;;
 'pr list '*) if [[ -f .git/pr ]]; then cat .git/pr; fi ;;
 'pr create '*) [[ ! -e .git/pr ]] && echo https://example.invalid/pr/1 | tee .git/pr ;;
 *) exit 1 ;;
esac""",
        )
        self.stub("codegraph", "exit 1")
        self.stub("cargo", "exit 0")

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)

    def commit(self, path, value):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(value + "\n")
        git("add", path)
        git("commit", "-qm", value)
        return git("rev-parse", "HEAD")

    def call(self, script, *, fail=False, step="test", run="parent", args=(), **inputs):
        env = dict(self.env, PLAYBOOK_STEP_ID=step, PLAYBOOK_RUN_ID=run)
        for k, v in inputs.items():
            env["PLAYBOOK_INPUT_" + k.upper()] = v if isinstance(v, str) else encode(v)
        proc = subprocess.run(
            [SCRIPTS / script, *args], capture_output=True, text=True, env=env, timeout=15, check=False
        )
        if fail:
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else {}

    def worker(self, t, job, base):
        name = t["id"]
        git("switch", "-qc", "playbooks/workshop-worker-" + name, "main")
        self.call("anchor.sh", base=base, root=self.base)
        self.assertEqual(git("rev-parse", "HEAD"), base)
        self.call("record.sh", base=base, verified=base, fail=True)
        sha = self.commit(t["owned_paths"][0], name)
        self.call("record.sh", base=base, verified=base, fail=True)
        report = {"commit": sha, "risks": [], "results": [{"id": "ac" + name, "evidence": "tested"}]}
        result = self.call("check.sh", run=name, base=base, report=report, packet=job["packet"])
        self.assertEqual(result["outcome"], "ok")
        proof = result["outputs"]
        self.call("record.sh", base=base, verified=proof["verified"])
        return {
            "key": name,
            "runId": name,
            "outcome": "completed",
            "output_commit": sha,
            "output_receipt": proof["receipt"],
        }

    def reject_invalid_joins(self, wave, results):
        for invalid in [[], results * 2, [dict(results[0], output_commit="invalid")] + results[1:]]:
            self.call("weave.py", **wave, results=invalid, fail=True)
        if len(results) > 1:
            duplicate = [results[0], dict(results[1], output_commit=results[0]["output_commit"])]
            self.assertIn(
                "Duplicate worker", self.call("weave.py", **wave, results=duplicate, fail=True)
            )
            duplicate_id = [results[0], results[0]]
            self.call("weave.py", **wave, results=duplicate_id, fail=True)

    def test_dag_and_publication(self):
        tasks = [task("A", "shared"), task("B", "other"), task("C", "shared", "A", "B")]
        inputs = {"base": self.base, "plan": tasks}
        parent = "playbooks/workshop-plan-test"
        git("switch", "-qc", parent)

        for i, group in enumerate([tasks[:2], tasks[2:]]):
            wave = self.call("schedule.py", **inputs)["outputs"]
            self.assertEqual(wave, self.call("schedule.py", **inputs)["outputs"])
            jobs, base = wave["batch"], wave["wave_base"]
            self.assertEqual(len(jobs), len(group))
            results = [self.worker(t, j, base) for t, j in zip(group, jobs)]
            git("switch", "-q", parent)
            self.reject_invalid_joins(wave, results)
            self.assertEqual(git("rev-parse", "HEAD"), base)
            for _ in range(2):
                join = self.call("weave.py", **wave, results=results[::-1])
                self.assertEqual(join["outputs"]["remaining"], "none")
            for _ in range(2):
                state = self.call("schedule.py", step="checkpoint", **inputs, results=results)
                self.assertEqual(state["outcome"], ["more", "done"][i])

        self.assertEqual(Path("shared").read_text(), "C\n")
        self.assertEqual(Path("other").read_text(), "B\n")
        inputs.update(state["outputs"])
        self.call("weave.py", args=["--check"], **inputs)
        self.publish(inputs)

        summary = summarize("parent")
        self.assertEqual(summary["runs"], 4)
        self.assertEqual(summary["events"]["verified"], 4)

    def publish(self, inputs):
        sha = git("rev-parse", "HEAD")
        report = {"commit": sha, "risks": [], "results": [{"id": "request", "evidence": "checked"}]}
        self.stub("npm", "exit 0")
        Path("node_modules/.bin").mkdir(parents=True)
        self.stub(
            "server",
            """while [[ "$1" != --port ]]; do shift; done
exec python3 -m http.server "$2" --bind 127.0.0.1""",
        )
        self.stub("browser", "exit 0")
        for cmd, name in [("vite", "server"), ("playwright", "browser")]:
            (Path("node_modules/.bin") / cmd).symlink_to(self.bin / name)
        verified = self.call("check.sh", report=report, **inputs)["outputs"]
        review_data = {
            "commit": sha,
            "verdict": "pass",
            "evidence": "acceptance checked",
            "findings": [],
        }
        approval = self.call("review.py", review=review_data, **verified)["outputs"]
        args = dict(**inputs, **approval, verified=sha)
        self.call("ship.sh", **(args | {"verified": self.base}), fail=True)
        Path("stray").touch()
        self.call("ship.sh", **args, fail=True)
        Path("stray").unlink()
        for _ in range(2):
            self.assertIn("pr_url", self.call("ship.sh", **args)["outputs"])
        self.assertEqual(git("rev-parse", "origin/main"), self.base)
        self.assertEqual(git("rev-parse", "origin/playbooks/workshop-plan-test"), sha)
        git("push", "-q", "origin", "HEAD:main")
        self.assertIn("main changed", self.call("ship.sh", **args, fail=True))

    def test_conflict_and_missing_commit(self):
        tasks = [task("Left", "shared"), task("Conflict", "shared"), task("Right", "other")]
        self.assertEqual(len(schedule.ready(tasks, set(), 3)), 2)
        jobs = [{"id": t["id"], "packet": factory.persist(t)} for t in tasks]
        results = [self.worker(t, j, self.base) for t, j in zip(tasks, jobs)]
        git("switch", "-qc", "playbooks/workshop-plan-test", "main")
        result = self.call("weave.py", batch=jobs, wave_base=self.base, results=results)
        self.assertEqual(
            result["outputs"]["remaining"], " ".join(r["output_commit"] for r in results[1:])
        )
        self.assertFalse(git("status", "--porcelain"))
        manifest = factory.persist(
            {
                "base": self.base,
                "plan": factory.digest(tasks),
                "done": {r["key"]: r["output_commit"] for r in results},
            }
        )
        args = {"base": self.base, "plan": tasks, "manifest": manifest}
        self.assertIn(
            "Missing worker commit", self.call("weave.py", args=["--check"], **args, fail=True)
        )
        self.assertIn("Missing worker commit", self.call("check.sh", **args, fail=True))

    def test_scope_and_untrusted_commands(self):
        job = task("A", "allowed")
        sha = self.commit("stray", "not allowed")
        err = self.call("check.sh", base=self.base, packet=factory.persist(job), fail=True)
        self.assertIn("Outside approved scope", err)
        Path("untracked").touch()
        self.call("record.sh", base=self.base, verified=sha, fail=True)
        self.assertIn(
            "High-risk", self.call("route.py", step="intake", task="auth migration", fail=True)
        )
        for task_text, mode in [("fix typo", "fast"), ("change known function", "standard")]:
            result = self.call("route.py", step="intake", task=task_text)
            self.assertEqual(result["outputs"]["mode"], mode)

    def test_context_contract(self):
        inputs = {
            "base": self.base,
            "brief": {
                "revision": self.base,
                "evidence": ["shared:x"],
                "verification": ["rust"],
                "invariants": [],
                "unknowns": [],
            },
        }
        self.call("context.py", **inputs)
        inputs["brief"]["revision"] = "stale"
        stale = self.call("context.py", **inputs)
        self.assertEqual(stale["outcome"], "verbose")
        self.assertIn("revision", stale["summary"])
        malformed = self.call("context.py", base=self.base, brief="not json")
        self.assertEqual(malformed["outcome"], "verbose")
        packed = self.call(
            "context.py",
            base=self.base,
            brief={
                "revision": self.base,
                "evidence": ["x"],
                "invariants": [],
                "unknowns": ["x" * 4400],
                "verification": ["rust"],
            },
        )
        self.assertEqual(packed["outcome"], "verbose")
        self.assertIn("4500", packed["summary"])
        invalid = self.call("plan.py", plan=[{"id": "incomplete"}])
        self.assertEqual(invalid["outcome"], "invalid")

    def test_worker_failure_and_repair_limit(self):
        job = task("A", "shared")
        packet = factory.persist(job)
        sha = self.commit("shared", "A")
        report = {"commit": sha, "risks": [], "results": [{"id": "acA", "evidence": "tested"}]}
        self.stub("cargo", "echo broken; exit 1")
        inputs = {"base": self.base, "packet": packet, "report": report}
        failed = self.call("check.sh", **inputs)
        self.assertEqual(failed["outcome"], "failed")
        self.call("record.sh", base=self.base, verified=failed["outputs"]["verified"], fail=True)
        self.stub("cargo", "echo EAI_AGAIN; exit 1")
        self.call("check.sh", **inputs, fail=True)
        self.env.update(PLAYBOOK_ATTEMPT="3", PLAYBOOK_FEEDBACK="defect")
        result = self.call("cycle.sh", packet=packet)["outputs"]
        self.assertEqual(result["feedback"], "defect")
        self.assertEqual(result["model"], route.STRONG)
        self.env["PLAYBOOK_ATTEMPT"] = "4"
        self.call("cycle.sh", fail=True)

    def test_graph_stale_and_missing(self):
        status = {
            "projectPath": str(Path.cwd()),
            "indexPath": str(Path.cwd() / ".codegraph"),
            "worktreeMismatch": None,
            "pendingChanges": {"added": 1},
            "index": {"state": "complete"},
        }
        with patch("context.graph", side_effect=[context.VERSION, "", "", encode(status)]):
            self.assertIn("stale", context.refresh())
        with patch("context.graph", side_effect=FileNotFoundError):
            self.assertIn("targeted", context.refresh())

    def test_reproduction(self):
        spec = {"path": "tests/repro.rs", "name": "fails_case", "marker": "REGRESSION_ASSERT"}
        self.commit(spec["path"], "fails_case REGRESSION_ASSERT")
        rejected = self.call("repro.py", base=self.base, test=spec)
        self.assertEqual(rejected["outcome"], "rejected")
        red_missing = self.call("repro.py", base=self.base, test=spec)
        self.assertEqual(red_missing["outcome"], "rejected")
        self.assertIn("reproduced", red_missing["summary"])
        self.stub("cargo", "echo command not found; exit 1")
        self.call("repro.py", base=self.base, test=spec, fail=True)
        self.call("repro.py", base=self.base, test={"bad": "spec"}, fail=True)
        self.stub(
            "cargo",
            """echo 'test fails_case ... FAILED'
echo 'panicked at tests/repro.rs REGRESSION_ASSERT'
echo '1 failed'; exit 101""",
        )
        key = self.call("repro.py", base=self.base, test=spec)["outputs"]["repro"]
        self.stub("cargo", "echo 'test fails_case ... ok'")
        from repro import regression

        with patch.dict(os.environ, self.env):
            regression(factory.fetch(key), self.base)
            self.commit(spec["path"], "weakened")
            with self.assertRaises(SystemExit):
                regression(factory.fetch(key), self.base)
