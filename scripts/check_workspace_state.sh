#!/usr/bin/env bash
# Read-only delivery-state snapshot for every independently versioned project.
# Usage: scripts/check_workspace_state.sh [--json]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
JSON=0
[ "${1:-}" = "--json" ] && JSON=1

projects=(platform-api bili-sync dysync.net MediaCrawler wechat-article-exporter faster-whisper yt-dlp)
printf '%-28s %-12s %-12s %-10s %s\n' PROJECT BRANCH HEAD DIRTY UNPUSHED
bad=0
for name in "${projects[@]}"; do
  dir="$ROOT/$name"
  if [ ! -d "$dir/.git" ]; then
    printf '%-28s %s\n' "$name" "(not a git repo)"
    continue
  fi
  branch="$(git -C "$dir" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
  head="$(git -C "$dir" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  dirty="$(git -C "$dir" status --porcelain | wc -l | tr -d ' ')"
  unpushed=0
  if git -C "$dir" rev-parse --abbrev-ref '@{u}' >/dev/null 2>&1; then
    unpushed="$(git -C "$dir" log --oneline '@{u}..HEAD' | wc -l | tr -d ' ')"
  fi
  if [ "$dirty" != "0" ] || [ "$unpushed" != "0" ]; then bad=1; fi
  printf '%-28s %-12s %-12s %-10s %s\n' "$name" "$branch" "$head" "$dirty" "$unpushed"
done
if [ "$JSON" = "1" ]; then
  echo "{\"clean\": $([ "$bad" = "0" ] && echo true || echo false)}"
fi
exit "$bad"
