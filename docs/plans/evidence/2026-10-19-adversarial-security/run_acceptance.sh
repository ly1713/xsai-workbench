#!/usr/bin/env bash
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
EVIDENCE="$ROOT/docs/plans/evidence/2026-10-19-adversarial-security"
TMP=/tmp/xsai-adversarial-security-20261019
API_PORT=9231

cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  wait ${API_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if ss -ltn "sport = :$API_PORT" 2>/dev/null | grep -q LISTEN; then
  echo "port $API_PORT is already in use" >&2
  exit 1
fi

rm -rf "$TMP"
mkdir -p "$TMP/data"
cd "$PLATFORM"
export PLATFORM_DATABASE_URL="sqlite:///$TMP/platform.db"
export PLATFORM_DATA_DIR="$TMP/data"
export PLATFORM_SERVE_FRONTEND=false
export PLATFORM_PORT="$API_PORT"
export PLATFORM_ACCOUNT_CHECK_INTERVAL=0
export PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0
export PLATFORM_CREDENTIAL_ENC_KEY="$(python3 -c 'import base64,os;print(base64.b64encode(os.urandom(32)).decode())')"
export PYTHONPATH="$PLATFORM:$ROOT"
export XSAI_DIST_DIR="$PLATFORM/web/dist"

uv run --extra browser uvicorn evidence_serve:app --app-dir "$EVIDENCE" --host 127.0.0.1 --port "$API_PORT" > "$TMP/api.log" 2>&1 &
API_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null || { cat "$TMP/api.log"; exit 1; }

uv run python "$EVIDENCE/seed.py" > "$TMP/seed.json"

XSAI_FRONT_URL="http://127.0.0.1:$API_PORT" XSAI_API_URL="http://127.0.0.1:$API_PORT" \
  uv run --extra browser python "$EVIDENCE/verify.py" | tee "$EVIDENCE/result.json"

cp "$TMP/api.log" "$EVIDENCE/api.log"
echo "acceptance complete"
