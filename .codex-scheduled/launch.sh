#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="${AQ_REPO_DIR:-$HOME/Projects/TLCN}"
RUN_DIR="$ROOT/.codex-scheduled"
mkdir -p "$RUN_DIR"
exec >> "$RUN_DIR/run-20261111-0404.log" 2>&1
printf '\n=== SCHEDULED RUN START UTC=%s LOCAL=%s ===\n' "$(date -u -Is)" "$(TZ=Asia/Ho_Chi_Minh date -Is)"
cd "$ROOT"
[[ -d .git && -s "$RUN_DIR/prompt.md" ]] || { echo 'Missing repo or prompt'; exit 2; }
# Conservative concurrency guard: if another Codex sandbox operates on this checkout, skip.
if pgrep -u "$(id -un)" -af 'codex-linux-sandbox' | grep -F "$ROOT" >/dev/null; then
  echo "SKIPPED: Another Codex sandbox appears to be active for $ROOT. Do not concurrently edit the checkout."
  exit 75
fi
# Export paths so the alias/function resolved by interactive bash receives correct locations.
export AQ_REPO_DIR="$ROOT" AQ_RUN_DIR="$RUN_DIR"
# NEW session: NO resume/fork/--last/--worktree. Keep the working tree as it is.
# workspace-write + never avoids unattended approval prompts without bypassing the sandbox.
status=0
bash -ic 'codex-a exec -C "$AQ_REPO_DIR" --sandbox workspace-write -c '\''approval_policy="never"'\'' -o "$AQ_RUN_DIR/final-answer.md" - < "$AQ_RUN_DIR/prompt.md"' || status=$?
echo "Codex exit status: $status"
exit "$status"
