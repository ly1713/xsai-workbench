# mcp-oauth-gateway

外挂型 OAuth 转接头：让 **Gemini 的 Cloud MCP** 这类「只能填 Server URL、不能填请求头」的
客户端，接上只认 `Authorization: Bearer sk-...` 的 platform-api `/mcp`。

**它不改 platform-api 一行源码。** 网关对外演一个标准 OAuth 2.1 授权服务器，
对内只拿一把普通 API Key 转发。

```
Gemini ──OAuth 2.1──▶ 网关 ──Bearer sk-...──▶ platform-api /mcp
         (标准协议)      │      (就是普通 Key)
                        └─ 4 张表 / 同意页 / 令牌，全在这里
```

## 为什么是外挂的

OAuth 是「某个客户端的接入形状」，不是平台能力。

- **只有少数客户端需要它。** Claude Code、Codex 都能自己填请求头，`sk-` 就够。
- **它带着一张数据库迁移和四张表。** 做进平台本体，等于所有部署（包括不接 Gemini 的）
  都背这份运维负担。
- **它是可替换的。** 哪天 Google 换了接入方式，删掉这个目录即可，平台不受影响。

平台本体因此保持**单一身份路径**（只认 API Key），权限规则只有一份。

## 形态：一个进程，两条边

| 边 | 对谁 | 做什么 |
|---|---|---|
| 对外 | Gemini 等 OAuth 客户端 | 动态注册、`/authorize` 同意页、`/token`、`.well-known` 元数据 |
| 对内 | platform-api `/mcp` | 用配置里的一把 `sk-` Key 转发，原样透传 JSON-RPC 与 SSE |

转发是**透明的**：MCP 的 Streamable HTTP 会话、`Mcp-Session-Id`、SSE 流都原样过。

## 快速开始

```bash
cp .env.example .env
# 必填两项：
#   GATEWAY_PUBLIC_BASE   本网关的对外地址（Gemini 填的那个源）
#   GATEWAY_UPSTREAM_KEY  在 platform-api 前端「AI 接入」页建的 API Key
docker compose up -d
```

然后在 Gemini 里填 **Server URL = `https://你的域名/mcp`**，OAuth 客户端 ID 与密钥
**两格都留空**（本网关支持动态注册）。

## 端点

| 路径 | 用途 |
|---|---|
| `POST /mcp` | 给客户端用的 MCP 端点（OAuth 保护） |
| `GET /.well-known/oauth-authorization-server` | RFC 8414 授权服务器元数据 |
| `GET /.well-known/oauth-protected-resource` | RFC 9728 受保护资源元数据 |
| `POST /register` | RFC 7591 动态客户端注册 |
| `GET /authorize` | 授权入口（跳同意页） |
| `GET/POST /oauth/consent` | 管理员同意页 |
| `POST /token` | 授权码 / 刷新令牌换 access_token |
| `POST /revoke` | 撤销令牌 |
| `GET /healthz` | 存活探针（不含任何密钥信息） |

## 安全边界（必须知道）

- **同意页要管理员密码。** 动态注册是公开接口，`client_id` 不是秘密；若拿到
  client_id 就能换令牌，OAuth 等于更麻烦的匿名访问。所以 `/authorize` 只暂存请求，
  必须由管理员登录确认后，才签发授权码。
- **一把 Upstream Key 对应一份权限。** 网关不做自己的 scope 模型——它能做什么，
  完全等于那把 `sk-` Key 能做什么。想只读，就在平台建一把 `read` Key。
- **令牌只存 sha256 哈希**，明文仅签发时返回一次（与 API Key 同）。
- **`GATEWAY_UPSTREAM_KEY` 是明文凭证**，只放 `.env` / 容器环境变量，不进镜像、
  不进日志、不进截图。
- **公网必须 HTTPS。** OAuth 令牌在 URL 与请求头里传输，明文 HTTP 等于公开凭证。

## 与 NAS 的关系

只给自己 NAS 用：网关与 platform-api 同一台机器、同一 compose 网络，网关走
`http://platform-api:9100/mcp` 内网直连，只有网关的 443 暴露到公网。部署步骤见
`deploy/README.md`。

## 测试

```bash
uv run pytest -q
```

`scripts/acceptance_gemini_style.py` 是端到端验收脚本：它**模拟 Gemini 的行为**
（先读元数据 → 动态注册 → 走授权码 + PKCE → 拿令牌 → 调 MCP），并断言工具调用
真的落到了 platform-api 上。
