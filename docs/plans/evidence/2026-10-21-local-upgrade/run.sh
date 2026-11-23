#!/usr/bin/env bash
# Real source upgrade drill with the current upgrade orchestrator.
#
# The live checkout is dirty by design, so `git worktree add <commit>` cannot
# contain the working-tree fixes under test.  Create a disposable local clone
# of the current checkout, pin its main to the current commit, then add the
# v1.0.8 worktree from that clone.  The v1.0.8 checkout is patched with the
# exact current upgrade scripts (the version being tested).
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench/platform-api
EVIDENCE=/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-21-local-upgrade
TREE=/tmp/xsai-local-upgrade-20261021
DATA=/tmp/xsai-local-upgrade-data-20261021
CLONE=/tmp/xsai-local-upgrade-clone-20261021
PORT=9511

cleanup() {
  local pidfile pid
  for pidfile in "$DATA/server.pid" "$DATA/worker.pid"; do
    [ -f "$pidfile" ] || continue
    pid="$(cat "$pidfile" 2>/dev/null || true)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
    fi
  done
  if [ -d "$CLONE" ]; then
    git -C "$CLONE" worktree remove --force "$TREE" >/dev/null 2>&1 || true
  fi
  # Remove only resources created by this drill.  The data directory contains a
  # disposable SQLite database and secret.key; leaving it behind would keep a
  # test credential on disk.
  if [ -d "$TREE" ]; then
    find "$TREE" -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$TREE" 2>/dev/null || true
  fi
  if [ -d "$CLONE" ]; then
    find "$CLONE" -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$CLONE" 2>/dev/null || true
  fi
  if [ -d "$DATA" ]; then
    find "$DATA" -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$DATA" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

cleanup
[ ! -e "$TREE" ] || { echo "!! 临时 worktree 目录仍被占用：$TREE" >&2; exit 1; }
[ ! -e "$CLONE" ] || { echo "!! 临时 clone 目录仍被占用：$CLONE" >&2; exit 1; }

git clone --quiet "$ROOT" "$CLONE"
git -C "$CLONE" fetch --quiet --tags "$ROOT"
git -C "$CLONE" worktree add --detach "$TREE" refs/tags/v1.0.8 > "$EVIDENCE/worktree.log" 2>&1
cd "$TREE"

export PLATFORM_LOCAL_ENV_FILE="$TREE/.env.local-install"
export PLATFORM_DATA_DIR="$DATA"
export PLATFORM_PORT="$PORT"
export PLATFORM_HOST=127.0.0.1
export SKIP_BROWSER=1
export SKIP_TRANSCRIBE=1

./scripts/install-local.sh --port "$PORT" > "$EVIDENCE/install-v108.log" 2>&1
curl -fsS "http://127.0.0.1:$PORT/api/system/version" > "$EVIDENCE/version-v108.json"
sha256sum app/static/index.html > "$EVIDENCE/static-before.sha256"

# Install the exact orchestrator under test (not v1.0.8's historical version).
for file in scripts/upgrade.sh scripts/backup-local.sh scripts/restore-local.sh; do
  cp "$ROOT/$file" "$file"
done
mkdir -p scripts/lib
cp "$ROOT/scripts/lib/local-install.sh" scripts/lib/local-install.sh
echo 'patched v1.0.8 checkout with current local upgrade orchestration' > "$EVIDENCE/orchestrator-patch.txt"

PLATFORM_DATABASE_URL="sqlite:///$DATA/platform.db" PLATFORM_DATA_DIR="$DATA" \
  PLATFORM_CREDENTIAL_KEY_FILE="$DATA/secret.key" \
  .venv/bin/python - <<'PY'
from app.db import SessionLocal
from app.models import SystemSetting

db = SessionLocal()
try:
    db.merge(SystemSetting(key="upgrade_probe", value="before-upgrade"))
    db.commit()
finally:
    db.close()
PY

PLATFORM_VERSION=v1.0.9 MODE=local ./scripts/upgrade.sh v1.0.9 > "$EVIDENCE/upgrade.log" 2>&1
curl -fsS "http://127.0.0.1:$PORT/api/system/version" > "$EVIDENCE/version-v109.json"
sha256sum app/static/index.html > "$EVIDENCE/static-after.sha256"

# The process must serve the rebuilt static package, not just leave it on disk.
curl -fsS "http://127.0.0.1:$PORT/" > "$EVIDENCE/index-after.html"
grep -q 'id="app"' "$EVIDENCE/index-after.html"

MARKER=$(PLATFORM_DATABASE_URL="sqlite:///$DATA/platform.db" PLATFORM_DATA_DIR="$DATA" \
  PLATFORM_CREDENTIAL_KEY_FILE="$DATA/secret.key" \
  .venv/bin/python - <<'PY'
from app.db import SessionLocal
from app.models import SystemSetting

db = SessionLocal()
try:
    row = db.get(SystemSetting, "upgrade_probe")
    print(row.value if row else "")
finally:
    db.close()
PY
)

python3 - "$EVIDENCE" "$MARKER" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
before = json.loads((root / "version-v108.json").read_text("utf8"))
after = json.loads((root / "version-v109.json").read_text("utf8"))
before_static = (root / "static-before.sha256").read_text().split()[0]
after_static = (root / "static-after.sha256").read_text().split()[0]
body = {
    "passed": (
        sys.argv[2] == "before-upgrade"
        and after.get("db_in_sync") is True
        and before_static != after_static
    ),
    "marker": sys.argv[2],
    "version_before": before,
    "version_after": after,
    "static_index_before_sha256": before_static,
    "static_index_after_sha256": after_static,
    "static_changed": before_static != after_static,
    "served_page_has_app": True,
}
(root / "result.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), "utf8")
if not body["passed"]:
    raise SystemExit(1)
PY

echo 'source upgrade frontend acceptance complete'
