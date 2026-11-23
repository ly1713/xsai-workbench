#!/usr/bin/env bash
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
TMP=/tmp/xsai-cfg-accept-20261018
API_PORT=9201
WEB_PORT=5201

cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "${WORKER_PID:-}" ]] && kill "$WORKER_PID" 2>/dev/null || true
  [[ -n "${WEB_PID:-}" ]] && kill "$WEB_PID" 2>/dev/null || true
  wait ${API_PID:-} ${WORKER_PID:-} ${WEB_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

rm -rf "$TMP"
mkdir -p "$TMP/storage"
cd "$PLATFORM"

export PLATFORM_DATABASE_URL="sqlite:///$TMP/platform.db"
export PLATFORM_DATA_DIR="$TMP/data"
export PLATFORM_SERVE_FRONTEND=false
export PLATFORM_PORT="$API_PORT"
export PLATFORM_ACCOUNT_CHECK_INTERVAL=0
export PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0

uv run --extra browser uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" > "$TMP/api.log" 2>&1 &
API_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

uv run python "$ROOT/docs/plans/evidence/2026-10-18-capabilities-scheduling/seed.py"

uv run python -m app.workers.runner > "$TMP/worker.log" 2>&1 &
WORKER_PID=$!

cd "$ROOT/platform-api/web"
VITE_API_TARGET="http://127.0.0.1:$API_PORT" npx vite --host 127.0.0.1 --port "$WEB_PORT" > "$TMP/web.log" 2>&1 &
WEB_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1 \
    && curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

cd "$PLATFORM"
export XSAI_PLATFORM_DIR="$PLATFORM"
XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_API_URL="http://127.0.0.1:$API_PORT" \
  uv run python "$ROOT/docs/plans/evidence/2026-10-18-capabilities-scheduling/verify_ui.py" | tee "$TMP/result.json"

echo "acceptance complete"
