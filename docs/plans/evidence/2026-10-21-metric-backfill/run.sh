#!/usr/bin/env bash
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench
PLATFORM="$ROOT/platform-api"
EVIDENCE="$ROOT/docs/plans/evidence/2026-10-21-metric-backfill"
TMP=/tmp/xsai-metric-backfill-accept
API_PORT=9413
WEB_PORT=5213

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
unset PLATFORM_DB_HOST PLATFORM_DB_PORT PLATFORM_DB_USER PLATFORM_DB_PASSWORD PLATFORM_DB_NAME

.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" > "$TMP/api.log" 2>&1 &
API_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$API_PORT/api/system/version" >/dev/null || { cat "$TMP/api.log"; exit 1; }

.venv/bin/python "$EVIDENCE/seed.py"

cd "$PLATFORM/web"
VITE_API_TARGET="http://127.0.0.1:$API_PORT" npx vite --host 127.0.0.1 --port "$WEB_PORT" > "$TMP/web.log" 2>&1 &
WEB_PID=$!
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1; then break; fi
  sleep 1
done
curl -fsS "http://127.0.0.1:$WEB_PORT/" >/dev/null || { cat "$TMP/web.log"; exit 1; }

curl -fsS -c "$TMP/cookie" -H 'Content-Type: application/json' \
  -d '{"password":"accept1234"}' "http://127.0.0.1:$WEB_PORT/api/auth/login" >/dev/null
curl -fsS -b "$TMP/cookie" "http://127.0.0.1:$WEB_PORT/api/dashboard/summary" \
  | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["metric_coverage"]["play"] == {"known":1,"total":3}, d'

# The server-side backfill must cover both null snapshots and absent snapshots,
# while leaving the article out of the video play denominator.
curl -fsS -b "$TMP/cookie" -H 'Content-Type: application/json' \
  -d '{"platform":"douyin","limit":500}' "http://127.0.0.1:$WEB_PORT/api/assets/refresh-metrics/bulk" \
  > "$TMP/bulk.json"
python3 - "$TMP/bulk.json" <<'PY'
import json
import sys

body = json.load(open(sys.argv[1], encoding="utf-8"))
assert body["matched"] == 2, body
assert len(body["job_ids"]) == 2, body
print(json.dumps(body))
PY

cd "$PLATFORM"
for screen in desktop narrow; do
  case "$screen" in
    desktop) viewport=1440x900 ;;
    narrow) viewport=390x844 ;;
  esac
  XSAI_FRONT_URL="http://127.0.0.1:$WEB_PORT" XSAI_SCREEN="$screen" XSAI_VIEWPORT="$viewport" \
    .venv/bin/python "$EVIDENCE/verify.py" > "$EVIDENCE/result-$screen.json"
done

.venv/bin/python - "$EVIDENCE" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
parts = {
    name: json.loads((root / f"result-{name}.json").read_text("utf8"))
    for name in ("desktop", "narrow")
}
summary = {"passed": all(part["passed"] for part in parts.values()), "viewports": parts}
(root / "result.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), "utf8")
if not summary["passed"]:
    raise SystemExit(1)
PY

echo "metric backfill acceptance complete"
