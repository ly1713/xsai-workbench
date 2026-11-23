#!/usr/bin/env bash
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
EVIDENCE="$ROOT/docs/plans/evidence/2026-10-19-observability"
TMP=/tmp/xsai-observability-accept-20261019
API_PORT=9210
WEB_PORT=5210

cleanup() {
  [[ -n "${API_PID:-}" ]] && kill "$API_PID" 2>/dev/null || true
  [[ -n "${WEB_PID:-}" ]] && kill "$WEB_PID" 2>/dev/null || true
  wait ${API_PID:-} ${WEB_PID:-} 2>/dev/null || true
}
trap cleanup EXIT INT TERM

if ss -ltn "sport = :$API_PORT" 2>/dev/null | grep -q LISTEN \
  || ss -ltn "sport = :$WEB_PORT" 2>/dev/null | grep -q LISTEN; then
  echo "ports $API_PORT/$WEB_PORT are already in use" >&2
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

uv run --extra browser uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" > "$TMP/api.log" 2>&1 &
API_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null || { cat "$TMP/api.log"; exit 1; }

cd "$PLATFORM/web"
VITE_API_TARGET="http://127.0.0.1:$API_PORT" npx vite --host 127.0.0.1 --port "$WEB_PORT" > "$TMP/web.log" 2>&1 &
WEB_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null || { cat "$TMP/web.log"; exit 1; }

cd "$PLATFORM"
for screen in desktop narrow; do
  if [[ "$screen" == desktop ]]; then viewport=1440x900; else viewport=390x844; fi
  # Each viewport mutates alert state (acknowledge), so reseed independently
  # to verify both from the same initial conditions.
  SEED="$(uv run python "$EVIDENCE/seed.py")"
  printf '%s\n' "$SEED" > "$TMP/seed-$screen.json"
  JOB_ID="$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["job_id"])' "$SEED")"
  EVENT_ID="$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["event_id"])' "$SEED")"
  ALERT_ID="$(python3 -c 'import json,sys;print(json.loads(sys.argv[1])["alert_id"])' "$SEED")"
  XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_API_URL="http://127.0.0.1:$API_PORT" \
  XSAI_JOB_ID="$JOB_ID" XSAI_EVENT_ID="$EVENT_ID" XSAI_ALERT_ID="$ALERT_ID" XSAI_SCREEN="$screen" XSAI_VIEWPORT="$viewport" \
    uv run --extra browser python "$EVIDENCE/verify_ui.py" | tee "$EVIDENCE/result-$screen.json"
done

uv run python - "$EVIDENCE" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
desktop = json.loads((root / "result-desktop.json").read_text("utf8"))
narrow = json.loads((root / "result-narrow.json").read_text("utf8"))
summary = {"passed": desktop["passed"] and narrow["passed"], "viewports": {"desktop": desktop, "narrow": narrow}}
(root / "result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")
if not summary["passed"]:
    raise SystemExit(1)
PY

echo "acceptance complete"
