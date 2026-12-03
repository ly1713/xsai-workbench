#!/usr/bin/env python3
"""端到端验收：**模拟 Gemini 的接入行为**跑通整条链。

验的不是「网关自己觉得对」，而是这条链真的通：

    Gemini 式客户端 → OAuth 授权 → 网关转发 → platform-api /mcp → 真实工具

具体做法：
1. 起一个**真的 platform-api**（孤立实例、临时库），打开远程 MCP；
2. 在它上面建一把 API Key（网关要用的那把上游 Key）；
3. 起网关，上游指向那个 platform-api；
4. 用**真实 MCP 客户端 SDK** 按 Gemini 的方式接入：先读元数据 → 动态注册 →
   走授权码 + PKCE → 拿令牌 → 用令牌连 /mcp → 调工具；
5. 断言工具返回的是 platform-api 的真实数据，而不是网关自己编的。

为什么不能用 mock：这一条链上真正容易错的地方全在**进程边界**上——令牌被换成
上游 Key、会话头双向透传、SSE 流式。mock 掉边界等于把要验的东西换成假设。

用法：
    python scripts/acceptance_gemini_style.py
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
GATEWAY_DIR = HERE.parent
PLATFORM_DIR = Path(
    os.environ.get("PLATFORM_API_DIR", "/www/wwwroot/xsai-workbench/platform-api")
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, timeout: float = 90.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2.0)
            if r.status_code < 500:
                return True
        except Exception:
            pass
        time.sleep(0.4)
    return False


class Report:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def step(self, name: str, ok: bool, detail: str = "") -> None:
        self.rows.append({"step": name, "ok": ok, "detail": detail})
        mark = "PASS" if ok else "FAIL"
        print(f"[{mark}] {name}" + (f" —— {detail}" if detail else ""), flush=True)

    @property
    def passed(self) -> bool:
        return bool(self.rows) and all(r["ok"] for r in self.rows)


async def main() -> int:
    report = Report()
    work = Path(os.environ.get("ACCEPTANCE_WORK", "/tmp/gw-acceptance"))
    work.mkdir(parents=True, exist_ok=True)

    platform_port = free_port()
    gateway_port = free_port()
    admin_pw = "accept-pw-" + secrets.token_hex(4)

    # ---------------------------------------------------------------- platform
    env = os.environ.copy()
    env.update(
        {
            "PLATFORM_DATABASE_URL": f"sqlite:///{work}/platform.db",
            "PLATFORM_DATA_DIR": f"{work}/data",
            "PLATFORM_ADMIN_PASSWORD": admin_pw,
            "PLATFORM_MCP_REMOTE_ENABLED": "true",
            "PLATFORM_MCP_ALLOWED_HOSTS": "127.0.0.1",
            "PLATFORM_MCP_REMOTE_ALLOW_OPERATE": "false",
            "PLATFORM_SERVE_FRONTEND": "false",
            "PLATFORM_ACCOUNT_CHECK_INTERVAL": "0",
            "PLATFORM_SUBSCRIPTION_SCAN_INTERVAL": "0",
        }
    )
    platform = subprocess.Popen(
        [
            str(PLATFORM_DIR / ".venv/bin/python"),
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(platform_port),
        ],
        cwd=str(PLATFORM_DIR),
        env=env,
        stdout=(work / "platform.log").open("w"),
        stderr=subprocess.STDOUT,
    )
    report.step(
        "platform-api 启动",
        wait_http(f"http://127.0.0.1:{platform_port}/api/auth/status"),
        f"port={platform_port}",
    )

    gateway = None
    try:
        # 初始化管理员 + 建一把上游 Key
        base = f"http://127.0.0.1:{platform_port}"
        httpx.post(f"{base}/api/auth/setup", json={"password": admin_pw}, timeout=20)
        tok = httpx.post(
            f"{base}/api/auth/login", json={"password": admin_pw}, timeout=20
        ).json()
        token = tok.get("access_token") or tok.get("token") or ""
        hdrs = {"Authorization": f"Bearer {token}"}
        created = httpx.post(
            f"{base}/api/ai/keys",
            json={"name": "gateway-upstream", "scopes": ["read", "breakdown"]},
            headers=hdrs,
            timeout=20,
        ).json()
        # 明文仅在创建响应里返回一次（字段名 api_key），之后库里只有哈希。
        upstream_key = created.get("api_key") or ""
        report.step(
            "在 platform-api 上建上游 API Key",
            bool(upstream_key),
            f"prefix={upstream_key[:6]}… len={len(upstream_key)}",
        )

        # ------------------------------------------------------------- gateway
        genv = os.environ.copy()
        genv.update(
            {
                "GATEWAY_PUBLIC_BASE": f"http://127.0.0.1:{gateway_port}",
                "GATEWAY_UPSTREAM_URL": f"{base}/mcp",
                "GATEWAY_UPSTREAM_KEY": upstream_key,
                "GATEWAY_ADMIN_PASSWORD": admin_pw,
                "GATEWAY_DATABASE_URL": f"sqlite:///{work}/gateway.sqlite",
                # 本机验收用 127.0.0.1 真起一个网关；生产永远走公网地址。
                "GATEWAY_ALLOW_PRIVATE_BASE": "1",
            }
        )
        gateway = subprocess.Popen(
            [
                str(GATEWAY_DIR / ".venv/bin/python"),
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(gateway_port),
            ],
            cwd=str(GATEWAY_DIR),
            env=genv,
            stdout=(work / "gateway.log").open("w"),
            stderr=subprocess.STDOUT,
        )
        gw = f"http://127.0.0.1:{gateway_port}"
        ok_up = wait_http(f"{gw}/healthz")
        report.step("网关启动", ok_up, f"port={gateway_port}")
        if not ok_up:
            return finish(report, work)

        # ------------------------------------------- 模拟 Gemini 的接入行为
        meta = httpx.get(f"{gw}/.well-known/oauth-authorization-server", timeout=10).json()
        report.step(
            "① 读授权服务器元数据",
            meta.get("issuer") == gw and meta.get("registration_endpoint") == f"{gw}/register",
            f"issuer={meta.get('issuer')}",
        )

        res_meta = httpx.get(f"{gw}/.well-known/oauth-protected-resource", timeout=10).json()
        report.step(
            "② 读受保护资源元数据",
            res_meta.get("resource") == f"{gw}/mcp",
            f"resource={res_meta.get('resource')}",
        )

        redirect_uri = "https://gemini.example.com/oauth/callback"
        reg = httpx.post(
            f"{gw}/register",
            json={
                "client_name": "Gemini (acceptance)",
                "redirect_uris": [redirect_uri],
                "token_endpoint_auth_method": "client_secret_post",
            },
            timeout=10,
        ).json()
        report.step(
            "③ 动态注册客户端",
            bool(reg.get("client_id")) and bool(reg.get("client_secret")),
            f"client_id={reg.get('client_id', '')[:18]}…",
        )

        # PKCE
        verifier = secrets.token_urlsafe(48)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        state = secrets.token_urlsafe(8)

        page = httpx.get(
            f"{gw}/authorize",
            params={
                "client_id": reg["client_id"],
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "mcp",
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
            timeout=10,
            follow_redirects=False,
        )
        ticket_m = re.search(r'name="ticket" value="([^"]+)"', page.text)
        report.step(
            "④ /authorize 只给同意页、不给授权码",
            page.status_code == 200 and bool(ticket_m) and "code=" not in page.text,
            f"status={page.status_code} ticket={'有' if ticket_m else '无'}",
        )

        consent = httpx.post(
            f"{gw}/oauth/consent",
            data={
                "ticket": ticket_m.group(1),
                "password": admin_pw,
                "decision": "approve",
            },
            timeout=10,
            follow_redirects=False,
        )
        loc = consent.headers.get("location", "")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
        report.step(
            "⑤ 管理员确认后拿到授权码",
            consent.status_code == 302 and "code" in q,
            f"status={consent.status_code} state_echo={q.get('state', [''])[0] == state}",
        )
        code = q["code"][0]

        tok_resp = httpx.post(
            f"{gw}/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": reg["client_id"],
                "client_secret": reg["client_secret"],
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
            timeout=10,
        )
        tokens = tok_resp.json()
        access = tokens.get("access_token", "")
        report.step(
            "⑥ 授权码 + PKCE 换到访问令牌",
            tok_resp.status_code == 200 and bool(access) and bool(tokens.get("refresh_token")),
            f"status={tok_resp.status_code} expires_in={tokens.get('expires_in')}",
        )

        # ------------------------------------ 用真 MCP SDK 连网关，调真工具
        from mcp import ClientSession
        from mcp.client.streamable_http import streamable_http_client

        # 这一版 SDK 把鉴权头交给调用方自己的 http 客户端（没有 headers 参数），
        # 所以显式建一个带 OAuth 令牌的 httpx2 客户端传进去——这正是客户端在
        # 「拿到 access_token 之后」该做的事。
        import httpx2

        http_client = httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {access}"}, timeout=60.0
        )
        async with streamable_http_client(
            f"{gw}/mcp", http_client=http_client
        ) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                tools = await session.list_tools()
                names = [t.name for t in tools.tools]
                report.step(
                    "⑦ MCP 握手（经网关）",
                    bool(init.server_info.name) and len(names) > 0,
                    f"server={init.server_info.name} tools={len(names)}",
                )
                report.step(
                    "⑧ 工具清单与 platform-api 同源",
                    len(names) >= 40 and "list_accounts" in names,
                    f"count={len(names)} 含 list_accounts={'list_accounts' in names}",
                )

                result = await session.call_tool("list_accounts", {})
                text = "".join(
                    c.text for c in result.content if getattr(c, "type", "") == "text"
                )
                payload = {}
                try:
                    payload = json.loads(text)
                except Exception:
                    pass
                report.step(
                    "⑨ 经网关调用真实工具（list_accounts）",
                    not result.is_error and isinstance(payload.get("items"), list),
                    f"isError={result.is_error} items={len(payload.get('items') or [])} 原文={text[:160]!r}",
                )

                # envelope 一致性：列表工具应统一成 items/count
                report.step(
                    "⑩ 列表工具信封一致（items/count）",
                    payload.get("count") == len(payload.get("items") or []),
                    f"count={payload.get('count')} items={len(payload.get('items') or [])}",
                )

        # 撤销后立刻失效
        httpx.post(f"{gw}/revoke", data={"token": access}, timeout=10)
        after = httpx.post(
            f"{gw}/mcp",
            json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
            headers={"Authorization": f"Bearer {access}"},
            timeout=10,
        )
        report.step(
            "⑪ 撤销令牌后立即拒绝",
            after.status_code == 401,
            f"status={after.status_code}",
        )
        await http_client.aclose()

    finally:
        for proc in (gateway, platform):
            if proc is not None:
                proc.terminate()
                try:
                    proc.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    proc.kill()

    return finish(report, work)


def finish(report: Report, work: Path) -> int:
    out = {
        "passed": report.passed,
        "steps": report.rows,
        "work_dir": str(work),
    }
    evidence = Path(
        os.environ.get(
            "ACCEPTANCE_EVIDENCE",
            str(GATEWAY_DIR / "docs/evidence/acceptance-gemini-style.json"),
        )
    )
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    total = len(report.rows)
    npass = sum(1 for r in report.rows if r["ok"])
    print(f"{'PASSED' if report.passed else 'FAILED'}: {npass}/{total} —— 证据 {evidence}")
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
