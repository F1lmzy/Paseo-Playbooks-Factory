#!/usr/bin/env bash
# No remote services, Paseo daemon, credentials, or model calls.
set -euo pipefail
scripts="$(cd "$(dirname "$0")/../scripts" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
git init -q -b main
git config user.name Factory
git config user.email test@example.invalid
git init -q --bare origin.git
echo /origin.git > .gitignore
git remote add origin "$tmp/origin.git"
echo base > shared
git add .
git commit -qm base
git push -q origin main
export PLAYBOOK_INPUT_BASE="$(git rev-parse HEAD)"

reject() {
  if "$@" >/dev/null 2>&1; then
    echo "Unexpected success: $*" >&2
    exit 1
  fi
}

worker() {
  git switch -qc "playbooks/workshop-worker-$1" main
  "$scripts/align.sh"
  reject "$scripts/snapshot.sh"
  echo "$1" > "$2"
  reject "$scripts/snapshot.sh"
  git add "$2"
  git commit -qm "$1"
  "$scripts/snapshot.sh" | node -pe 'JSON.parse(require("fs").readFileSync(0)).outputs.commit'
}

results() {
  node -e 'console.log(JSON.stringify(process.argv.slice(1).map(output_commit => ({outcome:"completed",output_commit}))))' "$@"
}

left="$(worker left shared)"
right="$(worker right other)"
conflict="$(worker conflict shared)"
git switch -qc playbooks/workshop-plan-test main
export PLAYBOOK_INPUT_RESULTS
PLAYBOOK_INPUT_RESULTS='[]'
reject "$scripts/join.py"
PLAYBOOK_INPUT_RESULTS="$(results "$left" invalid)"
reject "$scripts/join.py"
[[ "$(git rev-parse HEAD)" == "$PLAYBOOK_INPUT_BASE" ]]

PLAYBOOK_INPUT_RESULTS="$(results "$left" "$conflict" "$right")"
pending="$("$scripts/join.py")"
[[ "$pending" == *"$conflict $right"* ]]
[[ -z "$(git status --porcelain)" ]]
reject "$scripts/join.py" --check
"$scripts/verify.sh" 2>/dev/null | node -e '
  const result = JSON.parse(require("fs").readFileSync(0));
  if (result.outcome !== "failed" || !result.summary.includes("Missing worker commit")) process.exit(1);
'

git switch -qc playbooks/workshop-plan-clean main
PLAYBOOK_INPUT_RESULTS="$(results "$left" "$right")"
"$scripts/join.py" | grep -q none
"$scripts/join.py" --check
[[ "$(<shared)" == left && "$(<other)" == right ]]
"$scripts/join.py" | grep -q none  # safe replay after a lost script result

# Stub only the forge. Exercise real pushes to the disposable bare repository.
mkdir -p .git/bin
export PATH="$tmp/.git/bin:$PATH"
cat > .git/bin/gh <<'MOCK'
#!/usr/bin/env bash
case "$*" in
  'auth status') ;;
  'pr list --state open --base main --head '*)
    if [[ -f .git/pr ]]; then cat .git/pr; fi ;;
  'pr create --base main --head '*)
    [[ ! -e .git/pr ]] || exit 1
    echo https://example.invalid/pr/1 | tee .git/pr ;;
  *) exit 1 ;;
esac
MOCK
chmod +x .git/bin/gh
export PLAYBOOK_INPUT_VERIFIED="$PLAYBOOK_INPUT_BASE"
reject "$scripts/publish.sh"
PLAYBOOK_INPUT_VERIFIED="$(git rev-parse HEAD)"
touch stray
reject "$scripts/publish.sh"
rm stray
"$scripts/publish.sh" | grep -q pr_url
"$scripts/publish.sh" | grep -q pr_url
[[ "$(git rev-parse origin/main)" == "$PLAYBOOK_INPUT_BASE" ]]
[[ "$(git rev-parse origin/playbooks/workshop-plan-clean)" == "$PLAYBOOK_INPUT_VERIFIED" ]]

PLAYBOOK_ATTEMPT=3 PLAYBOOK_FEEDBACK=defect "$scripts/round.sh" | grep -q defect
PLAYBOOK_ATTEMPT=4 reject "$scripts/round.sh"
echo 'Factory smoke tests passed'
