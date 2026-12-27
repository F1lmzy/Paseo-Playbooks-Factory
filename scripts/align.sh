#!/usr/bin/env bash
set -euo pipefail
base="${PLAYBOOK_INPUT_BASE:?}"
[[ "$base" =~ ^[0-9a-f]{40}$ ]]
[[ "$(git branch --show-current)" == playbooks/workshop-worker-* ]]
[[ -z "$(git status --porcelain)" ]]
# origin/main may have advanced while this child waited for a slot.
git merge-base --is-ancestor "$base" HEAD
if [[ "$(git rev-parse HEAD)" != "$base" ]]; then
  git merge-base --is-ancestor HEAD origin/main
  git reset --keep "$base"
fi
