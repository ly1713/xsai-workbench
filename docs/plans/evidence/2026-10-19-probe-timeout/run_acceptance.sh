#!/usr/bin/env bash
set -euo pipefail
ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
EVIDENCE="$ROOT/docs/plans/evidence/2026-10-19-probe-timeout"
TMP=/tmp/xsai-probe-accept-20261019
API_PORT=9218
WEB_PORT=5218
cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "${WEB_PID:-}" ]] && kill "$WEB_PID" 2>/dev/null || true
  wait ${API_PID:-} ${WEB_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM
rm -rf "$TMP"; mkdir -p "$TMP/data"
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
for _ in $(seq 1 60); do curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1 && break; sleep 1; done
uv run python "$EVIDENCE/seed.py" > "$TMP/seed.json"
cd "$PLATFORM/web"
VITE_API_TARGET="http://127.0.0.1:$API_PORT" npx vite --host 127.0.0.1 --port "$WEB_PORT" > "$TMP/web.log" 2>&1 &
WEB_PID=$!
for _ in $(seq 1 60); do curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1 && break; sleep 1; done
cd "$PLATFORM"
XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_DB_URL="$PLATFORM_DATABASE_URL" XSAI_DATA_DIR="$PLATFORM_DATA_DIR" XSAI_ENC_KEY="$PLATFORM_CREDENTIAL_ENC_KEY" XSAI_PLATFORM="$PLATFORM" uv run --extra browser python "$EVIDENCE/verify_ui.py" | tee "$EVIDENCE/result.json"
