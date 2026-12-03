# NAS MCP 远程端点部署事实快照
_采集时间: 2026-12-03T13:20:31Z_

## 版本
{"app_version":"v1.0.21","git_commit":"6a29a444d775bc665fcf139857ab1696ab83cbdd","build_time":"2026-12-03T12:48:37Z","version_source":"release_image","db_revision":"0036","db_head":"0036","db_in_sync":true}
## 容器
platform-api-db-1|postgres:17-alpine|Up 12 hours (healthy)|5432/tcp
platform-api-mcp-platform-api-mcp-1|ghcr.io/ly1713/platform-api:v1.0.21|Up 4 minutes (healthy)|127.0.0.1:9101->9100/tcp
platform-api-platform-api-1|ghcr.io/ly1713/platform-api:v1.0.21|Up 10 minutes (healthy)|0.0.0.0:9100->9100/tcp, [::]:9100->9100/tcp
platform-api-platform-updater-1|ghcr.io/ly1713/platform-api-updater:v1.0.18|Up 8 hours (healthy)|9100/tcp
platform-api-platform-worker-1|ghcr.io/ly1713/platform-api:v1.0.21|Up 9 minutes|9100/tcp

## 独立实例的调度任务
"cleanup_browser_sessions" to job store "default"
"cleanup_fetch_cache" to job store "default"

## 主实例的调度任务
"check_all_accounts" to job store "default"
"enqueue_due_subscriptions" to job store "default"
"enqueue_due_crawl_tasks" to job store "default"
"cleanup_browser_sessions" to job store "default"
"cleanup_fetch_cache" to job store "default"

## MCP 端点启动日志
2026-12-03 13:16:31,483 INFO platform.mcp_remote 远程 MCP 端点已启用：/mcp（Host 白名单：['mcp.xsai5.xyz', 'mcp.xsai5.xyz:*']）
2026-12-03 13:16:31,915 INFO platform.scheduler 调度器已启动，体检间隔 0 分钟
2026-12-03 13:16:32,068 INFO mcp.server.streamable_http_manager StreamableHTTP session manager started

## 隧道
active
enabled
