"""公网端到端验收：完全从**外部**按 Gemini 的方式接入，跑通整条链。

验的东西和 Gemini 真正经历的一致：
    公网 HTTPS → 元数据发现 → 动态注册 → 授权码+PKCE → 同意页 → 令牌
    → 用令牌连 /mcp → 真调工具 → 拿到 platform-api 的真实数据 → 撤销

用法：
    python scripts/acceptance_public.py            # 默认 https://mcp-gw.xsai5.xyz
    GATEWAY_URL=https://x.example.com python scripts/acceptance_public.py
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import os
import re
import secrets
import sys
import urllib.parse

import httpx

GW = os.environ.get("GATEWAY_URL", "https://mcp-gw.xsai5.xyz").rstrip("/")
ADMIN = os.environ.get("GATEWAY_ADMIN_PASSWORD", "")
REDIRECT = "https://gemini.google.com/callback"

PASS, FAIL = [], []


def check(name: str, ok: bool, detail: str = "") -> None:
    (PASS if ok else FAIL).append(name)
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" :: {detail}" if detail and not ok else ""))


async def main() -> int:
    if not ADMIN:
        print("需要 GATEWAY_ADMIN_PASSWORD 环境变量")
        return 2

    async with httpx.AsyncClient(base_url=GW, timeout=60, follow_redirects=False) as c:
        # 1. 元数据：issuer 必须与访问地址逐字符一致
        md = (await c.get("/.well-known/oauth-authorization-server")).json()
        check("issuer 与公网地址一致", md.get("issuer") == GW, str(md.get("issuer")))

        pr = (await c.get("/.well-known/oauth-protected-resource")).json()
        check("resource 指向 /mcp", pr.get("resource") == f"{GW}/mcp", str(pr.get("resource")))
        check("授权服务器指向自己", pr.get("authorization_servers") == [GW])

        # 2. 未授权必须 401 且带 resource_metadata（客户端靠它找授权入口）
        r = await c.post("/mcp", json={"jsonrpc": "2.0", "method": "initialize", "id": 1})
        check("未授权返回 401", r.status_code == 401, str(r.status_code))
        wa = r.headers.get("www-authenticate", "")
        check("401 带 resource_metadata", "resource_metadata" in wa, wa[:80])

        # 3. 动态注册
        reg = (
            await c.post(
                "/register",
                json={
                    "client_name": "公网验收客户端",
                    "redirect_uris": [REDIRECT],
                    "token_endpoint_auth_method": "client_secret_post",
                },
            )
        ).json()
        check("动态注册返回 client_id", bool(reg.get("client_id")))

        # 4. PKCE
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        )

        # 5. 同意页
        page = await c.get(
            "/authorize",
            params={
                "client_id": reg["client_id"],
                "redirect_uri": REDIRECT,
                "response_type": "code",
                "scope": "mcp",
                "state": "acc-1",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        check("同意页可打开", page.status_code == 200, str(page.status_code))
        m = re.search(r'name="ticket" value="([^"]+)"', page.text)
        check("同意页带 ticket", bool(m))
        ticket = m.group(1)

        # 6. 错误密码必须被拒（这一条防止同意页形同虚设）
        bad = await c.post(
            "/oauth/consent",
            data={"ticket": ticket, "password": "definitely-wrong", "decision": "approve"},
        )
        check("错误管理员密码被拒", bad.status_code == 401, str(bad.status_code))

        # 7. 正确密码 → 授权码
        ok = await c.post(
            "/oauth/consent",
            data={"ticket": ticket, "password": ADMIN, "decision": "approve"},
        )
        check("同意后 302 回跳", ok.status_code == 302, str(ok.status_code))
        code = urllib.parse.parse_qs(urllib.parse.urlparse(ok.headers["location"]).query)["code"][0]

        # 8. 换令牌
        tok = (
            await c.post(
                "/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "client_id": reg["client_id"],
                    "client_secret": reg["client_secret"],
                    "redirect_uri": REDIRECT,
                    "code_verifier": verifier,
                },
            )
        ).json()
        at = tok.get("access_token", "")
        check("拿到 access_token", bool(at))
        check("有 refresh_token", bool(tok.get("refresh_token")))

    # 9. 用真实 MCP SDK 接入（和 Gemini 走同一套）
    #
    # **必须在「授权码重放」测试之前做**：按设计，重放已用过的授权码会连带撤销
    # 该次授权签出的令牌（防「码被截获后两边各换一份」）。把重放测在前面，后面
    # 拿到的就是死令牌，表现为握手失败——那不是链有问题。

    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    hc = httpx.AsyncClient(headers={"Authorization": f"Bearer {at}"}, timeout=60)
    async with streamable_http_client(f"{GW}/mcp", http_client=hc) as streams:
        read, write = streams[0], streams[1]
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            check("MCP 握手成功", bool(init.server_info), str(getattr(init, "server_info", "")))

            tools = await session.list_tools()
            names = [t.name for t in tools.tools]
            check("工具列表非空", len(names) > 0, f"{len(names)} 个")

            res = await session.call_tool("list_accounts", {})
            text = res.content[0].text if res.content else ""
            check("list_accounts 拿到真实数据", '"items"' in text and not res.is_error, text[:120])

            res = await session.call_tool("search_assets", {"limit": 1})
            text = res.content[0].text if res.content else ""
            check("search_assets 拿到真实数据", '"items"' in text and not res.is_error, text[:120])

    async with httpx.AsyncClient(base_url=GW, timeout=30) as c:
        # 10. 授权码一次性：重放必须失败
        replay = await c.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": reg["client_id"],
                "client_secret": reg["client_secret"],
                "redirect_uri": REDIRECT,
                "code_verifier": verifier,
            },
        )
        check("授权码不可重放", replay.status_code >= 400, str(replay.status_code))

        # 11. 重放顺手撤销了令牌（安全设计），此时原令牌应当已失效。
        r = await c.post(
            "/mcp",
            json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
            headers={"Authorization": f"Bearer {at}"},
        )
        check("授权码重放会连带撤销令牌", r.status_code == 401, str(r.status_code))

    print(f"\n{PASS.__len__()} PASS / {FAIL.__len__()} FAIL")
    if FAIL:
        print("失败项：" + ", ".join(FAIL))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
