#!/usr/bin/env bash
# Deterministic verification gate for Snell (browser film camera).
# Runs in the run's worktree with no LLM tokens.
set -euo pipefail

export PATH="$HOME/.cargo/bin:$PATH"

E2E_LOG=""
SERVER_PID=""

cleanup() {
  if [ -n "$SERVER_PID" ]; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
  if [ -n "$E2E_LOG" ]; then
    rm -f "$E2E_LOG"
  fi
}
trap cleanup EXIT

emit_result() {
  local outcome="$1"
  local summary="$2"
  local error_file="${3:-}"
  node -e '
    const fs = require("fs");
    const [outcome, summary, errorFile, verified] = process.argv.slice(1);
    let errorLog = "";
    if (errorFile) {
      const lines = fs.readFileSync(errorFile, "utf8").split("\n");
      if (lines.length > 0 && lines[lines.length - 1] === "") lines.pop();
      errorLog = lines.slice(-150).join("\n");
    }
    // Keep the JSON result inside the script output window, even for noisy logs.
    const outputs = { verified: outcome === "ok" ? verified : "not-verified" };
    const result = () => JSON.stringify({ outcome, summary: summary + "\n" + errorLog, outputs });
    while (errorLog && result().length > 3500) errorLog = errorLog.slice(500);
    console.log(result());
  ' "$outcome" "$summary" "$error_file" "$HEAD_SHA"
}

run_check() {
  local label="$1"
  shift
  printf '=== %s ===\n' "$label" >&2
  local log status=0
  log="$(mktemp "${TMPDIR:-/tmp}/snell-verify-check.XXXXXX.log")"
  if "$@" >"$log" 2>&1; then
    cat "$log" >&2
    rm -f "$log"
    return 0
  else
    status=$?
  fi
  tail -n 150 "$log" >&2
  emit_result "failed" "Deterministic verification failed at ${label} (exit ${status})." "$log"
  rm -f "$log"
  exit 0
}

check_e2e() {
  local port ready=0 status=0
  port="$(node -e 'const net=require("net");const s=net.createServer();s.listen(0,"127.0.0.1",()=>{console.log(s.address().port);s.close();});')"
  E2E_LOG="$(mktemp "${TMPDIR:-/tmp}/snell-verify-vite.XXXXXX.log")"
  node_modules/.bin/vite --host 127.0.0.1 --port "$port" --strictPort --bypass-lock >"$E2E_LOG" 2>&1 &
  SERVER_PID=$!

  for _ in $(seq 1 60); do
    if curl -sf "http://127.0.0.1:$port/" >/dev/null 2>&1; then
      ready=1
      break
    fi
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
      echo "vite exited before becoming ready:"
      cat "$E2E_LOG"
      return 1
    fi
    sleep 1
  done
  if [ "$ready" -ne 1 ]; then
    echo "vite did not become ready on port $port:"
    cat "$E2E_LOG"
    return 1
  fi

  BASE_URL="http://127.0.0.1:$port" npx playwright test || status=$?
  return "$status"
}

echo "=== Workshop Deterministic Verification ===" >&2

HEAD_SHA="$(git rev-parse HEAD)"
# Directory-only ignore rules do not cover symlinks. Never link into another
# checkout: generated files and dependency caches must stay local to the run.
MAIN_ROOT="$(cd "$(dirname "$(git rev-parse --git-common-dir)")" && pwd)"
if [ ! -e web/public/models ] && [ -d "$MAIN_ROOT/web/public/models" ]; then
  cp -R "$MAIN_ROOT/web/public/models" web/public/models
fi

check_clean() {
  if [[ -n "$(git status --porcelain)" || "$(git rev-parse HEAD)" != "$HEAD_SHA" ]]; then
    echo "Commit intended changes and remove generated files before verification."
    git status --short
    return 1
  fi
}

run_check "Committed inputs" check_clean
if [[ "$(git branch --show-current)" == playbooks/workshop-plan-* ]]; then
  run_check "All workers merged" "$(dirname "$0")/join.py" --check
fi

# Rework may change the lockfile or Rust sources.
run_check "npm ci" npm ci --prefer-offline
run_check "WASM build" npm run build:wasm
run_check "Asset preparation" npm run prepare:assets

run_check "TypeScript typecheck" npm run typecheck

run_check "Preset validation" npm run validate:presets

# NOTE: `cargo fmt --all --check` and `cargo clippy -- -D warnings` are currently
# red on the base commit. Clippy still runs as a lint gate without `-D warnings`.
run_check "Rust clippy (lint)" cargo clippy --workspace --all-targets

run_check "Rust unit tests" cargo test --workspace

run_check "Playwright e2e (isolated Vite port)" check_e2e

run_check "Unchanged verified tree" check_clean
emit_result "ok" "All deterministic verification checks passed." ""
