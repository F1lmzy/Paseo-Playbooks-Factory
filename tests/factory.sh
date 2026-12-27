#!/usr/bin/env bash
# No daemon, credentials, network, models or real PRs.
set -euo pipefail
cd "$(dirname "$0")/.."
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
PYTHONPATH="$PWD/scripts" python3 -B -m unittest discover -s tests -v
if [[ -n "${PLAYBOOKS_PLUGIN:-}" ]]; then
  node tests/plugin.cjs
fi
echo 'Factory smoke tests passed'
