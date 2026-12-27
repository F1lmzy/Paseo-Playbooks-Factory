#!/usr/bin/env bash
set -euo pipefail
if (( PLAYBOOK_ATTEMPT > 3 )); then
  echo "Rework budget exhausted. Human diagnosis required." >&2
  exit 1
fi
exec python3 -B "$(dirname "$0")/route.py"
