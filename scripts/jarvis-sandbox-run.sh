#!/usr/bin/env bash
set -euo pipefail

REPO="Baha539/open-jarvis-build"
BASE_BRANCH="\${2:-jarvis-autonomy-task-recovery}"
TASK_COMMAND="\${1:-}"
if [[ -z "$TASK_COMMAND" ]]; then
  echo "Usage: jarvis-sandbox-run.sh '<command>' [base-branch]"
  exit 2
fi

if ! command -v gh >/dev/null 2>&1 || ! command -v git >/dev/null 2>&1; then
  echo "Install GitHub CLI and Git first: pkg install -y gh git curl"
  exit 2
fi
if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  echo "GitHub authorization required. Run: gh auth login --hostname github.com --git-protocol https --web"
  exit 3
fi

gh auth setup-git --hostname github.com
REQUEST_ID="$(date -u +%Y%m%dT%H%M%S)-$$"
SANDBOX_BRANCH="jarvis-sandbox-$REQUEST_ID"
ROOT="$HOME/jarvis-sandbox"
WORK="$ROOT/work-$REQUEST_ID"
OUT="$ROOT/results-$REQUEST_ID"
mkdir -p "$ROOT" "$OUT"
trap 'rm -rf "$WORK"' EXIT

echo "Creating disposable runner branch: $SANDBOX_BRANCH"
git clone --quiet --depth 1 --single-branch --branch "$BASE_BRANCH" "https://github.com/$REPO.git" "$WORK"
git -C "$WORK" switch --quiet -c "$SANDBOX_BRANCH"
printf '%s' "$TASK_COMMAND" > "$WORK/.jarvis-sandbox-task.txt"
git -C "$WORK" config user.name "Jarvis Sandbox"
git -C "$WORK" config user.email "jarvis-sandbox@users.noreply.github.com"
git -C "$WORK" add .jarvis-sandbox-task.txt
git -C "$WORK" commit --quiet -m "chore: submit isolated Jarvis task $REQUEST_ID"
git -C "$WORK" push --quiet -u origin "$SANDBOX_BRANCH"

RUN_ID=""
for attempt in $(seq 1 30); do
  RUN_ID="$(gh run list --repo "$REPO" --workflow jarvis-sandbox.yml --branch "$SANDBOX_BRANCH" --event push --limit 5 --json databaseId --jq '.[0].databaseId // empty' 2>/dev/null || true)"
  if [[ -n "$RUN_ID" ]]; then break; fi
  sleep 2
done
if [[ -z "$RUN_ID" ]]; then
  echo "Sandbox workflow did not appear. Branch retained for diagnosis: $SANDBOX_BRANCH"
  exit 4
fi

echo "SANDBOX_RUN_ID=$RUN_ID"
set +e
gh run watch "$RUN_ID" --repo "$REPO" --exit-status
WATCH_STATUS=$?
set -e

gh run view "$RUN_ID" --repo "$REPO" --log > "$OUT/workflow.log" 2>&1 || true
gh run download "$RUN_ID" --repo "$REPO" --name jarvis-sandbox-output --dir "$OUT" >/dev/null 2>&1 || true

echo "=== SANDBOX STDOUT ==="
cat "$OUT/stdout.log" 2>/dev/null || true
echo
echo "=== SANDBOX STDERR ==="
cat "$OUT/stderr.log" 2>/dev/null || true
echo
echo "=== GIT STATUS ==="
cat "$OUT/git-status.txt" 2>/dev/null || true
echo
echo "=== EXIT CODE ==="
cat "$OUT/exit-code.txt" 2>/dev/null || true
echo
echo "SANDBOX_RESULTS=$OUT"
echo "SANDBOX_BRANCH=$SANDBOX_BRANCH"
echo "SANDBOX_RUN_URL=https://github.com/$REPO/actions/runs/$RUN_ID"

if [[ "$WATCH_STATUS" -ne 0 ]]; then
  exit "$WATCH_STATUS"
fi
exit 0
