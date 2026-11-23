# 登录会话撤销验收（2026-10-18）

## 实现

- 登录 token 带数据库中的非秘密 `session_epoch` 前缀。
- 登出撤销当前 Bearer/Cookie 对应的 token，并发送 Cookie 删除。
- 改密更新密码哈希后递增 epoch，所有旧 token 立即失效；前端同时清掉本地 token 并回到登录页。
- `require_admin` 与 `require_admin_or_scope` 共用带数据库 epoch 校验的 `token_valid()`。

## 验收结果

| 项 | 结果 |
|---|---|
| 退出登录后旧 Bearer | `401` |
| 修改密码后旧 Bearer | `401` |
| 改密后前端本地 token | 已清空，自动回到登录页 |
| 浏览器错误 | `console_errors=[]`、`page_errors=[]`、`api_5xx=[]` |

## 证据

- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-auth-revocation/result.json`
- `/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-auth-revocation/relogin-after-password-change-1440.png`

## 自动化

- `uv run pytest tests/test_auth_revocation.py tests/test_accounts_api.py tests/test_route_security.py -q` -> 12 passed
