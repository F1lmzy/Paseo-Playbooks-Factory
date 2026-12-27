#!/usr/bin/env bash
set -euo pipefail
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Uncommitted work cannot be handed off" >&2
  exit 1
fi
if [[ "$(git rev-parse HEAD)" != "${PLAYBOOK_INPUT_VERIFIED:?}" ]]; then
  echo "HEAD differs from focused verification" >&2
  exit 1
fi
if [[ -n "${PLAYBOOK_INPUT_BASE:-}" ]]; then
  git merge-base --is-ancestor "$PLAYBOOK_INPUT_BASE" HEAD
  if git diff --quiet "$PLAYBOOK_INPUT_BASE" HEAD; then
    echo "Worker produced no changes" >&2
    exit 1
  fi
fi
printf '{"outputs":{"commit":"%s"}}\n' "$(git rev-parse HEAD)"
