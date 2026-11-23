#!/usr/bin/env bash
# 星采 Stargather 官网 → 香港服务器（cai.xsai5.xyz）
#
# 用法：./deploy-hk.sh
# 作用：把 site/ 目录整体同步到 HK 的 /var/www/cai，并校验线上可用。
#
# 前置：本机 ~/.ssh/config 里已有 nexai-hk（cai.xsai5.xyz 所在香港机）。
# 站点是纯静态页面，不需要重启任何服务；nginx 直接发文件。
set -euo pipefail

HOST="${HOST:-nexai-hk}"
REMOTE_DIR="${REMOTE_DIR:-/var/www/cai}"
DOMAIN="${DOMAIN:-https://cai.xsai5.xyz}"
SRC="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$SRC/.." && pwd)"
DEMO_DIST="${DEMO_DIST:-$ROOT/platform-api/web/dist-demo}"

# The landing page links /demo/ in several CTAs.  A successful site deploy with
# a missing demo is a broken first-run experience, so verify the build inputs
# before touching the server and the live result after the reload.
echo "==> 校验演示站构建产物"
[ -f "$DEMO_DIST/index.html" ] || { echo "!! 缺少 $DEMO_DIST/index.html（先 npm run build:demo）"; exit 1; }
[ -s "$DEMO_DIST/demo-data/snapshot.json" ] || { echo "!! 演示快照 demo-data/snapshot.json 缺失或为空"; exit 1; }
[ -n "$(find "$DEMO_DIST/assets" -maxdepth 1 -name '*.js' -print -quit 2>/dev/null)" ] \
  || { echo "!! 演示构建缺少 JS 资源"; exit 1; }
# Every asset referenced by the demo shell must exist locally; a stale
# index.html pointing at a deleted hash is exactly the 404 we are guarding.
python3 - "$DEMO_DIST/index.html" <<'PY'
import re
import sys
from pathlib import Path

index = Path(sys.argv[1])
text = index.read_text("utf-8")
refs = re.findall(r'(?:src|href)="(/demo/assets/[^"]+|/assets/[^"]+)"', text)
if not refs:
    raise SystemExit("!! demo index.html references no built assets")
missing = [ref for ref in refs if not (index.parent / ref.lstrip("/demo/").lstrip("/")).is_file()]
if missing:
    raise SystemExit("!! missing demo assets: " + ", ".join(missing))
print(f"  demo shell references {len(refs)} built assets")
PY

echo "==> 校验宣传片产物"
for f in assets/video/stargather-promo-v9-720p.mp4 \
         assets/video/stargather-promo-v9-1080p.mp4 \
         assets/video/stargather-promo-v9-poster.jpg; do
  [ -s "$SRC/$f" ] || { echo "!! 缺少 $SRC/$f"; exit 1; }
done
# 只有文件还不够：确认 1080p 真的是 mp4（ftyp 头），别把半截转码产物发上去。
python3 - "$SRC/assets/video/stargather-promo-v9-1080p.mp4" "$SRC/assets/video/stargather-promo-v9-poster.jpg" <<'PY'
import sys
from pathlib import Path

video = Path(sys.argv[1])
if video.read_bytes()[4:8] != b"ftyp":
    raise SystemExit("!! 1080p 宣传片不是有效 mp4（缺 ftyp 头）")
poster = Path(sys.argv[2])
if poster.read_bytes()[:2] != b"\xff\xd8":
    raise SystemExit("!! 封面帧不是有效 JPEG")
print(f"  promo video ok: {video.stat().st_size // 1024 // 1024} MB, poster ok")
PY

echo "==> 打包 $SRC"
TARBALL="$(mktemp /tmp/cai-site-XXXXXX.tar.gz)"
trap 'rm -f "$TARBALL"' EXIT
tar czf "$TARBALL" -C "$SRC" \
  --exclude='./tools' --exclude='./output' --exclude='./deploy-hk.sh' \
  --exclude='./.git' --exclude='./*.sh' \
  .

echo "==> 上传到 $HOST:$REMOTE_DIR"
scp -q "$TARBALL" "$HOST:/tmp/cai-site.tar.gz"
ssh "$HOST" "set -e
  mkdir -p '$REMOTE_DIR'
  # 保留旧版本一份，便于回滚
  if [ -d '$REMOTE_DIR' ] && [ -n \"\$(ls -A '$REMOTE_DIR' 2>/dev/null)\" ]; then
    rm -rf '${REMOTE_DIR}.prev'
    cp -a '$REMOTE_DIR' '${REMOTE_DIR}.prev'
  fi
  tar xzf /tmp/cai-site.tar.gz -C '$REMOTE_DIR'
  rm -f /tmp/cai-site.tar.gz
  chown -R www-data:www-data '$REMOTE_DIR'
  nginx -t
  systemctl reload nginx
"

echo "==> 校验 $DOMAIN"
# 首页 hero 就是宣传片播放器，视频和封面缺任何一个都是坏掉的首屏。
for path in / /mobile.html /demo/ /demo/demo-data/snapshot.json \
            /assets/vendor/gsap.min.js /assets/art/orbit-knowledge.webp \
            /assets/video/stargather-promo-v9-poster.jpg \
            /assets/video/stargather-promo-v9-720p.mp4; do
  code=$(curl -sS -m 20 -o /dev/null -w '%{http_code}' "$DOMAIN$path")
  printf '  %-46s %s\n' "$path" "$code"
  [ "$code" = "200" ] || { echo "!! $path 返回 $code"; exit 1; }
done

echo "==> 完成。上一版本备份在 $REMOTE_DIR.prev"
