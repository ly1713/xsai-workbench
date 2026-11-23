#!/usr/bin/env bash
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
EVIDENCE="$ROOT/docs/plans/evidence/2026-10-19-workflow-dag"
TMP=/tmp/xsai-workflow-accept-20261019
API_PORT=9209
WEB_PORT=5209

if ss -ltn "sport = :$API_PORT" 2>/dev/null | grep -q LISTEN \
  || ss -ltn "sport = :$WEB_PORT" 2>/dev/null | grep -q LISTEN; then
  echo "ports $API_PORT/$WEB_PORT are already in use" >&2
  exit 1
fi

cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "${WEB_PID:-}" ]] && kill "$WEB_PID" 2>/dev/null || true
  wait ${API_PID:-} ${WEB_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

rm -rf "$TMP"
mkdir -p "$TMP/storage" "$TMP/data"
cd "$PLATFORM"

export PLATFORM_DATABASE_URL="sqlite:///$TMP/platform.db"
export PLATFORM_DATA_DIR="$TMP/data"
export PLATFORM_SERVE_FRONTEND=false
export PLATFORM_PORT="$API_PORT"
export PLATFORM_ACCOUNT_CHECK_INTERVAL=0
export PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0
export PLATFORM_CREDENTIAL_ENC_KEY="$(python3 -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')"

uv run --extra browser uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" > "$TMP/api.log" 2>&1 &
API_PID=$!
API_READY=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1 \
    && uv run python -c "import sqlite3; c=sqlite3.connect('$TMP/platform.db'); assert c.execute(\"select count(*) from sqlite_master where type='table' and name='pipeline_step'\").fetchone()[0]==1"; then API_READY=1; break; fi
  sleep 1
done
if [[ "$API_READY" != 1 ]]; then
  cat "$TMP/api.log" >&2
  exit 1
fi

SEED_OUTPUT="$(uv run python "$EVIDENCE/seed.py")"
printf '%s\n' "$SEED_OUTPUT" > "$TMP/seed.json"
ASSET_ID="$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["asset_id"])' "$SEED_OUTPUT")"

cd "$PLATFORM/web"
VITE_API_TARGET="http://127.0.0.1:$API_PORT" npx vite --host 127.0.0.1 --port "$WEB_PORT" > "$TMP/web.log" 2>&1 &
WEB_PID=$!
WEB_READY=0
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1; then WEB_READY=1; break; fi
  sleep 1
done
if [[ "$WEB_READY" != 1 ]]; then
  cat "$TMP/web.log" >&2
  exit 1
fi

cd "$PLATFORM"
XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_API_URL="http://127.0.0.1:$API_PORT" \
XSAI_ASSET_ID="$ASSET_ID" XSAI_SCREEN=desktop XSAI_VIEWPORT=1440x900 \
  uv run --extra browser python "$EVIDENCE/verify_ui.py" \
  | tee "$EVIDENCE/result-desktop.json"

XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_API_URL="http://127.0.0.1:$API_PORT" \
XSAI_ASSET_ID="$ASSET_ID" XSAI_SCREEN=narrow XSAI_VIEWPORT=390x844 \
  uv run --extra browser python "$EVIDENCE/verify_ui.py" \
  | tee "$EVIDENCE/result-narrow.json"

uv run python - "$EVIDENCE" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
desktop = json.loads((root / "result-desktop.json").read_text("utf8"))
narrow = json.loads((root / "result-narrow.json").read_text("utf8"))
summary = {
    "passed": bool(desktop["passed"] and narrow["passed"]),
    "viewports": {
        "desktop": desktop,
        "narrow": narrow,
    },
}
(root / "result.json").write_text(
    json.dumps(summary, ensure_ascii=False, indent=2),
    "utf8",
)
if not summary["passed"]:
    raise SystemExit(1)
PY

echo "acceptance complete"
