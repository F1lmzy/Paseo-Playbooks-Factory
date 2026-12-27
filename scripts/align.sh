#!/usr/bin/env bash
set -euo pipefail
base="${PLAYBOOK_INPUT_BASE:?}"
root="${PLAYBOOK_INPUT_ROOT:-$base}"
[[ "$base" =~ ^[0-9a-f]{40}$ && "$root" =~ ^[0-9a-f]{40}$ ]]
[[ "$(git branch --show-current)" == playbooks/workshop-worker-* ]]
[[ -z "$(git status --porcelain)" ]]
# A later wave starts from the integrated stack, not necessarily origin/main.
git merge-base --is-ancestor "$root" "$base"
if [[ "$(git rev-parse HEAD)" != "$base" ]]; then
  git merge-base --is-ancestor "$root" HEAD
  git merge-base --is-ancestor HEAD origin/main
  git reset --keep "$base" >&2
fi
