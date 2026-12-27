// Offline integration test against an installed paseo-playbooks checkout.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const ts = require("typescript");
const plugin = process.env.PLAYBOOKS_PLUGIN;

require.extensions[".ts"] = function load(module, file) {
  const compilerOptions = {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, esModuleInterop: true,
  };
  const result = ts.transpileModule(fs.readFileSync(file, "utf8"), { compilerOptions });
  module._compile(result.outputText, file);
};
const { loadPlaybooks } = require(path.join(plugin, "server/loader.ts"));
const engine = require(path.join(plugin, "server/engine.ts"));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "workshop-plugin-"));
fs.mkdirSync(tmp + "/.paseo/plugins", { recursive: true });
fs.symlinkSync(process.cwd(), tmp + "/.paseo/plugins/playbooks", "dir");
process.on("exit", () => fs.rmSync(tmp, { recursive: true, force: true }));

const now = new Date().toISOString();
const start = { agentId: "fixture", now, brief: "", readonlySnapshot: null };
function runOf(playbook, inputs) {
  return engine.newRun({
    id: "run_fixture", workspaceId: "fixture", workspaceDir: tmp,
    projectId: "test", branch: null, managerAgentId: "", playbook, inputs, now,
  });
}

function step(run, id, outputs = {}, outcome = "success") {
  const { attempt } = engine.startAttempt(run, id, start);
  for (const [name, value] of Object.entries(attempt.inputs)) {
    assert.notEqual(value.value, "(none)", id + " missing " + name);
  }
  engine.completeStep(run, id, { outcome, outputs, now });
  return attempt.inputs;
}

function wave(run, worker, id, base, more) {
  step(run, "schedule", { batch: [{ id, packet: "abc" }], wave_base: base });
  assert.equal(engine.startFanout(run, "build", start).error, null);
  const fan = run.steps.build.fanout;
  const child = fan.children[0];
  assert.equal(child.inputs.base, base);
  const job = runOf(worker, child.inputs);
  step(job, "align");
  const route = { model: "test", skills: "none", feedback: "none", graph: "ready" };
  for (const outcome of ["failed", "ok"]) {
    step(job, "cycle", { ...route, task: id });
    step(job, "implement", { report: "result" });
    step(job, "focused", { verified: id, receipt: "proof" }, outcome);
  }
  step(job, "snapshot", { commit: id });
  assert.equal(job.status, "completed");
  Object.assign(child, { status: "completed", runId: id, outputs: job.outputs });
  engine.completeStep(run, "build", { ...engine.fanoutResult(fan), now });
  const args = step(run, "join", { remaining: "none" }, "merged");
  assert.equal(JSON.parse(args.results.value)[0].output_receipt, "proof");
  step(run, "checkpoint", { manifest: id }, more ? "more" : "done");
}

function delivery(run) {
  const route = { model: "test", skills: "none", feedback: "none", graph: "ready" };
  for (const verdict of ["changes_requested", "pass"]) {
    step(run, "deliver.cycle", route);
    step(run, "deliver.implement", { report: "result" });
    step(run, "deliver.verify", { verified: "sha", receipt: "receipt" }, "ok");
    step(run, "deliver.inspect", { review: "result" });
    step(run, "deliver.adjudicate", { approval: "decision" }, verdict);
  }
  step(run, "deliver.publish", { pr_url: "https://example.invalid/pr/1" });
  assert.equal(run.status, "completed");
}

loadPlaybooks(tmp, { includeGlobal: false }).then(({ entries, diagnostics }) => {
  assert.deepEqual(diagnostics, []);
  for (const entry of entries) assert.deepEqual(entry.errors, []);
  const books = Object.fromEntries(entries.map(e => [e.id, e.playbook]));
  const run = runOf(books["workshop-plan"], { feature: "fixture" });
  step(run, "context", { base: "base", graph: "ready" });
  step(run, "explore", { brief: "packet" });
  step(run, "packet", {}, "ok");
  step(run, "plan", { plan: "tasks", integration: "acceptance" });
  step(run, "validate", {}, "ok");
  assert.deepEqual(engine.readySteps(run), ["approve_plan"]);
  const gate = engine.requestGate(run, "approve_plan", "", now);
  engine.decideGate(run, gate.id, { via: "human", decision: "approved", now });
  wave(run, books["workshop-worker"], "A", "base", true);
  wave(run, books["workshop-worker"], "B", "stack", false);
  delivery(run);
  const task = runOf(books["workshop-task"], { task: "fixture" });
  step(task, "intake", { mode: "fast" });
  step(task, "context", { base: "base", graph: "ready" });
  delivery(task);
  const bug = runOf(books["bug-repro"], { report: "fixture" });
  step(bug, "context", { base: "base", graph: "ready" });
  step(bug, "investigate", { findings: "fixture" });
  step(bug, "repro_test", { test: "test" });
  step(bug, "reproduce", { repro: "proof" }, "ok");
  delivery(bug);
  console.log("Playbooks loader and engine simulations passed");
});
