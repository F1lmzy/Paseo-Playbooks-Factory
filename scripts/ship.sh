#!/usr/bin/env bash
set -euo pipefail

if [[ "$(git rev-parse HEAD)" != "${PLAYBOOK_INPUT_VERIFIED:?}" ]]; then
  echo "HEAD changed after verification" >&2
  exit 1
fi
branch="$(git branch --show-current)"
case "$branch" in
  playbooks/workshop-plan-*) "$(dirname "$0")/weave.py" --check ;;
  playbooks/workshop-task-*|playbooks/bug-repro-*) ;;
  *) echo "Not a delivery branch: $branch" >&2; exit 1 ;;
esac

# Never stage files produced by tests or push an unreviewed worktree.
if [[ -n "$(git status --porcelain)" ]] || git rev-parse -q --verify MERGE_HEAD >/dev/null; then
  echo "Dirty worktree or incomplete merge" >&2
  exit 1
fi
python3 -B "$(dirname "$0")/approved.py"
# Refuse stale bases. A required merge queue/CI check closes the post-fetch race.
git fetch --quiet origin main
if [[ "$(git rev-parse FETCH_HEAD)" != "${PLAYBOOK_INPUT_BASE:?}" ]]; then
  echo "main changed: re-run from the current base" >&2
  exit 1
fi
changes="$(git diff --name-only "$PLAYBOOK_INPUT_BASE" HEAD)"
if [[ -z "$changes" ]]; then
  echo "No change to publish" >&2
  exit 1
fi

gh auth status >&2
git push -u origin "$PLAYBOOK_INPUT_VERIFIED:refs/heads/$branch" >&2
url="$(gh pr list --state open --base main --head "$branch" --json url --jq '.[0].url // empty')"
if [[ -z "$url" ]]; then
  url="$(gh pr create --base main --head "$branch" --fill)"
fi
[[ "$url" == https://* ]]
node -e 'console.log(JSON.stringify({summary: process.argv[1], outputs: {pr_url: process.argv[1]}}))' "$url"
