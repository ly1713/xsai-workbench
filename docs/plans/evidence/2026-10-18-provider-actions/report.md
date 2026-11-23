# 供应商测试连接与模型发现接线验收（2026-10-18）

## 环境

- 隔离 SQLite：`/tmp/xsai-provider-accept-20261018/platform.db`
- 真实后端：`127.0.0.1:9203`；真实 Vite：`127.0.0.1:5203`
- 浏览器：本机 Playwright Chromium，`1440×900`
- 外部供应商 HTTP 仅替换为固定模型清单；页面点击、API、鉴权和数据库落库均为真实链路
- 未触碰现有 `:9100`、`:5173` 服务

## 结果

| 验收项 | 结果 |
|---|---|
| 连接测试 | 点击后后端请求成功，供应商 `last_test_status=ok`、`last_test_error=""` |
| 读取模型 | 点击后页面展示 `model-a`、`model-b` |
| 共享读取路径 | `preview-models`、`discover-models` 与连接测试复用 `_fetch_model_names()` |
| 密钥保护 | 响应只返回 `sk-a****cret`，完整密钥不出现在 API 响应或测试错误中 |
| 浏览器错误 | `console_errors=[]`、`page_errors=[]`、`api_5xx=[]` |

## 证据

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-provider-actions/provider-actions-1440.png`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-provider-actions/result.json`

## 自动化

- `uv run pytest tests/test_model_discovery_contract.py -q` -> 4 passed
- `cd web && npm run build` -> 成功（仅既有 chunk size warning）
