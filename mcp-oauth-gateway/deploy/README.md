# 部署到 NAS（只给自建实例用）

目标：Gemini 能连上，而 **platform-api 一行源码都不用改**。

```
Gemini ──https──▶ 反代 ──▶ 网关(:9300) ──http 内网──▶ platform-api(:9100)/mcp
```

## 前置

1. 一个能给 Gemini 用的**公网 HTTPS 域名**（如 `mcp.example.com`）。Gemini 不接受
   明文 HTTP，也不接受内网地址。
2. 一个能跑 Docker 的 NAS（本机已有 platform-api 栈）。
3. 在 platform-api 前端「AI 接入」页建一把 **API Key**——这就是网关的上游凭证。

## 步骤

### 1. 建 Key

platform-api 前端 →「AI 接入」→ 新建 API Key。

- 只做「取数 + 拆解 + 导出」→ scope 选 **read + breakdown** 就够。
- 需要远程写（建任务、扫码登录）才加 `operate`，并确认你能控制这把 Key 的存放。

> 这把这把 Key 的 scope 就是整条链的权限上限。网关不会放大它。

### 2. 放文件

把本目录的上级（`mcp-oauth-gateway/`）整个拷到 NAS，比如
`/vol1/1000/docker/mcp-oauth-gateway/`。

### 3. 配 `.env`

```bash
cd /vol1/1000/docker/mcp-oauth-gateway
cp .env.example .env
```

必填三项：

```ini
GATEWAY_PUBLIC_BASE=https://mcp.example.com   # Gemini 填的那个地址的源
GATEWAY_UPSTREAM_URL=http://platform-api:9100/mcp
GATEWAY_UPSTREAM_KEY=sk-你在第 1 步建的那把
GATEWAY_ADMIN_PASSWORD=你信任的一个强密码       # 同意页用它确认授权人
GATEWAY_UPSTREAM_HOST=mcp.example.com          # ★ 见下，接 platform-api 必须填
```

> **`GATEWAY_UPSTREAM_HOST` 是接 platform-api 时的必填项，漏了必踩坑。**
> platform-api 的远程 MCP 端点在 `/mcp` 之前先过 DNS-rebinding 防护
> （`PLATFORM_MCP_ALLOWED_HOSTS`），它**只认外部域名**。网关不写这一项时，
> httpx 会按上游 URL 自动把 `Host` 填成服务名（`platform-api:9100`），上游
> 一律回 `421 Invalid Host header`。
>
> 这个坑的恶劣之处在于**它只在工具调用时暴露**：元数据、动态注册、同意页、
> 令牌交换全都成功，客户端连接看起来是好的，一调工具就失败，而错误信息
> 完全指不到 `Host` 这一层。
>
> 填**上游白名单里已经有的那个域名**（和你直连 `mcp.example.com` 时用的同一个），
> 这样不必为了迁就网关去放宽上游的白名单。

> **`GATEWAY_PUBLIC_BASE` 是最容易配错、也最难自查的一项。**
> issuer 由它拼出，客户端会对 issuer 做**精确字符串**比对。写成内网地址
> （`http://127.0.0.1:9300`）会让 Gemini 报 `invalid issuer`，而那条错误信息
> 指不到配置本身。必须与你**访问网关用的公网地址**逐字符一致（含不含尾斜杠）。

### 4. 网络

网关要能用服务名访问 platform-api，所以得和它同一个 Docker 网络：

```bash
# 先看 platform-api 用的是哪个网络
docker network ls | grep platform
```

把 `docker-compose.yml` 里的 `networks.platform.name` 改成实际那个（默认是
`<compose项目名>_default`）。

### 5. 起

```bash
docker compose up -d --build
docker compose logs -f      # 看到「网关就绪：issuer=... 上游=...」即可
```

自检：

```bash
curl -s http://127.0.0.1:9300/healthz | jq
curl -s https://mcp.example.com/.well-known/oauth-authorization-server | jq '{issuer,authorization_endpoint,token_endpoint}'
```

**`issuer` 必须等于 `GATEWAY_PUBLIC_BASE`**，不一致就是配错了。

### 6. 反代

把 `mcp.example.com` 全量转发到网关（**不要只转 `/mcp`**）：

```nginx
server {
    listen 443 ssl http2;
    server_name mcp.example.com;

    # OAuth 的 SSE 是长连接，必须关缓冲，否则流式响应会被攒住。
    proxy_buffering off;
    proxy_read_timeout 3600s;

    location / {
        proxy_pass http://127.0.0.1:9300;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # SSE 需要
        proxy_set_header Connection "";
    }
}
```

> 与只转 `/mcp` 的老部署不同：**OAuth 需要 `/.well-known/*`、`/register`、
> `/authorize`、`/token` 都在同一个源下可达**。只转发 `/mcp` 会让客户端拿不到
> 元数据，表现为「连接失败」。

### 7. 在 Gemini 里填

| 字段 | 填什么 |
|---|---|
| Server URL | `https://mcp.example.com/mcp` |
| OAuth 客户端 ID | **留空** |
| OAuth 客户端密钥 | **留空** |

两格留空是**有意的**：网关支持动态注册（RFC 7591），Gemini 会自己去注册。

然后点连接 → 浏览器弹出同意页 → 输 `GATEWAY_ADMIN_PASSWORD` → 同意。

## 验收

在本机（或任意能访问该域名的地方）：

```bash
python scripts/acceptance_gemini_style.py
```

它会真起 platform-api + 网关，模拟 Gemini 走完整条链并断言工具调用真的落到
platform-api 上。**14 项全 PASS 才算通。**

线上只验连通性可以：

```bash
# 元数据对得上
curl -s https://mcp.example.com/.well-known/oauth-authorization-server | jq .issuer
# 未授权时必须是 401 且带 resource_metadata
curl -s -i -X POST https://mcp.example.com/mcp -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","method":"initialize","id":1}' | head -20
```

## 运维

| 动作 | 做法 |
|---|---|
| 看日志 | `docker compose logs -f` |
| 让某个客户端失效 | 在 platform-api 前端**禁用那把 Key**（网关所有令牌都经它转发） |
| 撤销单个客户端令牌 | `POST /revoke`，或在库里把 `oauth_token.revoked` 置真 |
| 改管理员密码 | 改 `.env` 的 `GATEWAY_ADMIN_PASSWORD`，`docker compose up -d` |
| 备份 | 只有 `data/`（SQLite），里面**只有令牌哈希**，没有明文令牌 |

## 故障排查

| 现象 | 原因 | 处理 |
|---|---|---|
| Gemini 报 `invalid issuer` | `GATEWAY_PUBLIC_BASE` 与访问地址不一致 | 改 `.env`，逐字符对齐 |
| 授权成功但工具全报 421 | `GATEWAY_UPSTREAM_HOST` 没填，上游 DNS-rebinding 拒了服务名 | 填成上游白名单里的外部域名 |
| 一直在转圈，没有同意页 | 反代只转了 `/mcp`，元数据拿不到 | 改成全量转发 |
| 同意页打不开 / 白屏不了 | 反代开了缓冲，SSE 被攒住 | `proxy_buffering off` |
| 授权成功但工具全报错 | `GATEWAY_UPSTREAM_KEY` 错了或那把 Key 被禁用 | 查 `docker compose logs`，重发一把 Key |
| `502 upstream_unreachable` | 网关连不到 platform-api | 检查两者是否在同一 Docker 网络、服务名对不对 |

## 这个方案不做什么

- **不新增权限模型。** 网关能做的，严格等于那把上游 Key 能做的。
- **不改 platform-api。** 升级 platform-api 不影响网关，反之亦然。
- **不存明文令牌。** 库里只有 sha256。
- **不是多租户。** 一把上游 Key，所有客户端共享同一份权限。要多人分权就在
  platform-api 上建多把 Key、跑多个网关实例。
