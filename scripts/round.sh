#!/usr/bin/env bash
set -euo pipefail
# Paseo's max_loops opens a human gate. Fail closed instead.
if (( PLAYBOOK_ATTEMPT > 3 )); then
  printf 'Rework budget exhausted: %s\n' "${PLAYBOOK_FEEDBACK:-}" >&2
  exit 1
fi
node -e 'console.log(JSON.stringify({outputs: {feedback: process.env.PLAYBOOK_FEEDBACK || "Initial pass"}}))'
