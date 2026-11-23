# 封面 SSRF 边界验收（2026-10-18）

## 实现

- 新增 `app/core/egress.py::fetch_image()`：只允许 http/https，解析 DNS 后拒绝私网/回环/链路本地/保留/云元数据地址。
- 校验后的 IP 通过 `_PinnedBackend` 固定到实际 TCP 连接，避免二次 DNS 换地址。
- 自行跟随重定向，最多 5 跳，每一跳重新校验；限制响应体积。
- `/api/assets/{id}/cover` 与理解服务的 `_ensure_cover()` 都走同一出口。
- 素材列表返回 `cover_allowed`；不安全封面不渲染 `<img>`，直接显示占位符。

## 验收结果

| 项 | 结果 |
|---|---|
| 私网/回环/元数据地址 | 拒绝 |
| 内网域名 | 拒绝 |
| 重定向 | 每跳复检、最多 5 跳 |
| 封面代理私有 URL | `422`，未连接内网 |
| 素材页 | 私有封面显示占位符，无控制台资源错误 |
| 浏览器错误 | `console_errors=[]`、`page_errors=[]`、`api_5xx=[]` |

## 证据

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-cover-ssrf/result.json`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-cover-ssrf/assets-private-cover-1440.png`

## 自动化

- `uv run pytest tests/test_egress_ssrf.py tests/test_dashboard_and_media.py tests/test_download_mirrors.py tests/test_understand_service.py -q` -> 47 passed
