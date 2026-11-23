#!/usr/bin/env bash
# Isolated Compose backup/restore drill against the real platform-data and pg volumes.
set -euo pipefail

ROOT=/www/wwwroot/xsai-workbench/platform-api
EVIDENCE=/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-21-docker-volume-restore
PROJECT=xsai-volrestore-20261021
PORT=9510
BACKUP_DIR="$EVIDENCE/backups"
ENV_FILE="$EVIDENCE/.env"

cleanup() {
  COMPOSE_PROJECT_NAME="$PROJECT" docker compose --env-file "$ENV_FILE" -p "$PROJECT" down -v --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT INT TERM

rm -rf "$BACKUP_DIR"
mkdir -p "$BACKUP_DIR"

cat > "$ENV_FILE" <<EOF
COMPOSE_PROJECT_NAME=$PROJECT
PLATFORM_IMAGE=platform-api
PLATFORM_VERSION=deploy-audit-20261021
PLATFORM_PORT=$PORT
PLATFORM_DB_USER=alice
PLATFORM_DB_PASSWORD=p@ss:word/
PLATFORM_DB_NAME=archive
PLATFORM_CREDENTIAL_ENC_KEY=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=
PLATFORM_ACCOUNT_CHECK_INTERVAL=0
PLATFORM_SUBSCRIPTION_SCAN_INTERVAL=0
PLATFORM_UPDATE_REPO=lianying1716/platform-api
EOF

# The operational scripts intentionally read Compose's normal environment.
# Export the same values here because this drill supplies a non-default env
# file path that Compose itself accepts via --env-file.
set -a
# shellcheck disable=SC1090
. "$ENV_FILE"
set +a

cd "$ROOT"
cleanup
COMPOSE_PROJECT_NAME="$PROJECT" docker compose --env-file "$ENV_FILE" -p "$PROJECT" up -d db platform-api platform-worker

for _ in $(seq 1 90); do
  if curl -fsS "http://127.0.0.1:$PORT/api/system/version" >/dev/null 2>&1; then break; fi
  sleep 2
done
curl -fsS "http://127.0.0.1:$PORT/api/system/version" > "$EVIDENCE/version-before.json"

COMPOSE_PROJECT_NAME="$PROJECT" docker compose --env-file "$ENV_FILE" -p "$PROJECT" exec -T db \
  psql -U alice -d archive -v ON_ERROR_STOP=1 -c \
  "CREATE TABLE restore_probe (marker text PRIMARY KEY); INSERT INTO restore_probe VALUES ('before-backup');" \
  > "$EVIDENCE/db-seed.txt"

DATA_VOLUME="$PROJECT"_platform-data
docker run --rm -v "$DATA_VOLUME":/data alpine sh -c \
  "printf '%s' before-backup > /data/restore-marker.txt; printf '%s' secret-before > /data/secret.key" \
  > "$EVIDENCE/data-seed.txt"

COMPOSE_PROJECT_NAME="$PROJECT" BACKUP_DIR="$BACKUP_DIR" PORT="$PORT" \
  PLATFORM_PORT="$PORT" ./scripts/backup.sh > "$EVIDENCE/backup.log" 2>&1
PKG=$(ls -1t "$BACKUP_DIR"/backup-*.tar.gz | head -n 1)
[ -s "$PKG" ] || { echo 'no backup package' >&2; exit 1; }
sha256sum -c "$PKG.sha256" > "$EVIDENCE/checksum.txt"
PKG_SHA=$(sha256sum "$PKG" | awk '{print $1}')

COMPOSE_PROJECT_NAME="$PROJECT" docker compose --env-file "$ENV_FILE" -p "$PROJECT" exec -T db \
  psql -U alice -d archive -v ON_ERROR_STOP=1 -c \
  "UPDATE restore_probe SET marker='destroyed';" > "$EVIDENCE/db-destroy.txt"
docker run --rm -v "$DATA_VOLUME":/data alpine sh -c \
  "printf '%s' destroyed > /data/restore-marker.txt" > "$EVIDENCE/data-destroy.txt"

COMPOSE_PROJECT_NAME="$PROJECT" BACKUP_DIR="$BACKUP_DIR" PORT="$PORT" \
  PLATFORM_PORT="$PORT" ./scripts/restore.sh "$PKG" > "$EVIDENCE/restore.log" 2>&1

for _ in $(seq 1 90); do
  if curl -fsS "http://127.0.0.1:$PORT/api/system/version" >/dev/null 2>&1; then break; fi
  sleep 2
done
curl -fsS "http://127.0.0.1:$PORT/api/system/version" > "$EVIDENCE/version-after.json"

DB_MARKER=$(COMPOSE_PROJECT_NAME="$PROJECT" docker compose --env-file "$ENV_FILE" -p "$PROJECT" exec -T db \
  psql -U alice -d archive -tAc 'SELECT marker FROM restore_probe')
DATA_MARKER=$(docker run --rm -v "$DATA_VOLUME":/data alpine cat /data/restore-marker.txt)
SECRET_MARKER=$(docker run --rm -v "$DATA_VOLUME":/data alpine cat /data/secret.key)

python3 - "$EVIDENCE" "$PKG" "$DB_MARKER" "$DATA_MARKER" "$SECRET_MARKER" "$PKG_SHA" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
body = {
    "passed": sys.argv[3].strip() == "before-backup"
    and sys.argv[4].strip() == "before-backup"
    and sys.argv[5].strip() == "secret-before",
    "project": "xsai-volrestore-20261021",
    "backup_basename": Path(sys.argv[2]).name,
    "backup_sha256": sys.argv[6],
    "db_marker": sys.argv[3].strip(),
    "data_marker": sys.argv[4].strip(),
    "secret_marker": sys.argv[5].strip(),
    "version_before": json.loads((root / "version-before.json").read_text("utf8")),
    "version_after": json.loads((root / "version-after.json").read_text("utf8")),
}
(root / "result.json").write_text(json.dumps(body, ensure_ascii=False, indent=2), "utf8")
if not body["passed"]:
    raise SystemExit(1)
PY

# Keep logs and hashes, not a copy of the customer-shaped database/files.
rm -rf "$BACKUP_DIR"
rm -f "$ENV_FILE"

echo 'docker volume restore acceptance complete'
