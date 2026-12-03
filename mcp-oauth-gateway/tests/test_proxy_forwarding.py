"""转发层测试：**不 mock 掉转发本身**，而是起一个真的上游服务。

为什么必须真起上游：这一次要验的正是「OAuth 令牌在边界上被换成上游 Key」——
把 forward() mock 掉，等于把要验的东西 swap 成了假设。上一版做在 platform-api
内部时，正是因为这类跨进程行为没有真实验证，才在「握手全绿、工具调用全 401」
上白查了两轮。
"""

from __future__ import annotations

import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from tests.conftest import authorize_and_consent, get_token, pkce_pair, register

UPSTREAM_KEY = "sk-upstream-test"
FAKE_UPSTREAM_PORT = 9987
# 上游白名单里「已经有的那一个外部域名」。网关必须原样把它当 Host 发过来，
# 而不是自动填成服务名 —— 后者是 421，且只在工具调用时才暴露。
UPSTREAM_HOST = "mcp.upstream.example.com"
ALLOWED_HOSTS = {UPSTREAM_HOST}

# 上游记录收到的请求，供断言检查。
SEEN: list[dict] = []


def _build_upstream() -> FastAPI:
    up = FastAPI()

    @up.api_route("/mcp", methods=["GET", "POST", "DELETE"])
    async def mcp(request: Request):
        body = await request.body()
        SEEN.append(
            {
                "method": request.method,
                "authorization": request.headers.get("authorization", ""),
                "session": request.headers.get("mcp-session-id", ""),
                "host": request.headers.get("host", ""),
                "body": body.decode("utf-8", "replace"),
            }
        )
        # 模拟 platform-api 的 DNS-rebinding 防护：只认外部域名，服务名一律 421。
        # 网关若没把 Host 补成外部域名，这里就是唯一的拦截点。
        if request.headers.get("host", "") not in ALLOWED_HOSTS:
            return JSONResponse(
                {"error": "Invalid Host header"},
                status_code=421,
                headers={"content-type": "application/json"},
            )
        auth = request.headers.get("authorization", "")
        if auth != f"Bearer {UPSTREAM_KEY}":
            return JSONResponse({"error": "上游拒绝：Key 不对"}, status_code=401)
        # 模拟 MCP 的会话发起响应：带 Mcp-Session-Id。
        resp = JSONResponse({"jsonrpc": "2.0", "id": 1, "result": {"ok": True}})
        resp.headers["Mcp-Session-Id"] = "sess-abc123"
        resp.headers["X-Secret-Debug"] = "should-not-leak"
        return resp

    @up.post("/mcp/stream")
    async def stream(request: Request):
        async def gen():
            for i in range(3):
                yield f"data: chunk-{i}\n\n".encode()

        return StreamingResponse(gen(), media_type="text/event-stream")

    return up


@pytest.fixture(scope="module")
def upstream_server():
    up = _build_upstream()
    config = uvicorn.Config(up, host="127.0.0.1", port=FAKE_UPSTREAM_PORT, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{FAKE_UPSTREAM_PORT}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture()
def live_client(tmp_path, monkeypatch, upstream_server):
    """把网关的上游指向真起的那个服务。"""
    monkeypatch.setenv("GATEWAY_PUBLIC_BASE", "https://mcp.example.com")
    monkeypatch.setenv("GATEWAY_UPSTREAM_URL", f"{upstream_server}/mcp")
    monkeypatch.setenv("GATEWAY_UPSTREAM_KEY", UPSTREAM_KEY)
    monkeypatch.setenv("GATEWAY_UPSTREAM_HOST", UPSTREAM_HOST)
    monkeypatch.setenv("GATEWAY_ADMIN_PASSWORD", "hunter2")
    monkeypatch.setenv("GATEWAY_DATABASE_URL", f"sqlite:///{tmp_path}/gw2.sqlite")

    import importlib

    from app import config, store

    config.reset_settings_for_tests()
    store.reset_for_tests()
    from app import main as main_module

    importlib.reload(main_module)

    from fastapi.testclient import TestClient

    SEEN.clear()
    with TestClient(main_module.app) as c:
        yield c
    store.reset_for_tests()
    config.reset_settings_for_tests()


def _get_access_token(client) -> str:
    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    r = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    )
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_mcp_without_token_is_rejected_with_discovery_hint(live_client):
    r = live_client.post("/mcp", json={"jsonrpc": "2.0", "method": "initialize", "id": 1})
    assert r.status_code == 401
    # 401 必须带 WWW-Authenticate 并指向资源元数据，否则客户端不知道去哪授权。
    assert "WWW-Authenticate" in r.headers
    assert "oauth-protected-resource" in r.headers["WWW-Authenticate"]


def test_mcp_with_bogus_token_is_rejected(live_client):
    r = live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert r.status_code == 401


def test_oauth_token_is_swapped_for_upstream_key(live_client):
    """这是网关存在的全部理由。

    客户端拿来的是 OAuth access_token；上游只认 sk-...。断言上游**真的**收到了
    上游 Key，且**没有**收到客户端那个令牌。
    """
    token = _get_access_token(live_client)
    r = live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200, r.text
    assert SEEN, "上游没收到任何请求"
    last = SEEN[-1]
    assert last["authorization"] == f"Bearer {UPSTREAM_KEY}"
    assert token not in last["authorization"]


def test_session_header_is_passed_back_to_client(live_client):
    """丢了 Mcp-Session-Id，客户端第二步就会被上游当成新会话。"""
    token = _get_access_token(live_client)
    r = live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.headers.get("mcp-session-id") == "sess-abc123"


def test_client_session_header_is_passed_upstream(live_client):
    """反向也要透传：客户端后续请求带的会话头必须到达上游。"""
    token = _get_access_token(live_client)
    live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "tools/list", "id": 2},
        headers={"Authorization": f"Bearer {token}", "Mcp-Session-Id": "sess-from-client"},
    )
    assert SEEN[-1]["session"] == "sess-from-client"


def test_response_headers_are_whitelisted(live_client):
    """上游的调试头不能被原样回给客户端——白名单默认拦截。"""
    token = _get_access_token(live_client)
    r = live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert "x-secret-debug" not in {k.lower() for k in r.headers}


def test_sse_stream_is_forwarded_incrementally(live_client):
    """SSE 必须流式转发。一次性读完会把常驻流变成「卡到超时」。"""
    token = _get_access_token(live_client)
    with live_client.stream(
        "POST",
        "/mcp/stream",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    ) as r:
        assert r.status_code == 200
        chunks = b"".join(r.iter_bytes()).decode()
    assert "chunk-0" in chunks and "chunk-2" in chunks


def test_host_header_is_rewritten_to_upstream_allowlist(live_client):
    """网关必须把 Host 补成上游白名单里的外部域名。

    不补的后果是**整条 OAuth 全绿、每次工具调用 421**：客户端发来的 Host 是网关
    自己的域名，直传上游没意义，所以转发层会丢掉它；丢掉之后 httpx 会按
    ``upstream_url`` 自动填服务名，而上游的 DNS-rebinding 白名单只认外部域名。
    这个坑只有在「真上游会校验 Host」时才露头，假上游不校验就永远看不到。
    """
    token = _get_access_token(live_client)
    r = live_client.post(
        "/mcp",
        json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200, r.text
    assert SEEN[-1]["host"] == UPSTREAM_HOST


def test_request_body_is_forwarded_unchanged(live_client):
    """JSON-RPC 是上游的业务协议，网关不该改写它。"""
    token = _get_access_token(live_client)
    payload = '{"jsonrpc":"2.0","method":"tools/call","id":9,"params":{"name":"list_accounts"}}'
    live_client.post(
        "/mcp", content=payload,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    assert SEEN[-1]["body"] == payload


def test_revoked_token_stops_working(live_client):
    """撤销后必须立刻拒绝——这是管理员下线的那个动作真正生效的地方。"""
    token = _get_access_token(live_client)
    ok = live_client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ok.status_code == 200

    live_client.post("/revoke", data={"token": token})
    after = live_client.post(
        "/mcp", json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert after.status_code == 401


def test_upstream_down_returns_actionable_502(tmp_path, monkeypatch):
    """上游不通时给可操作的错误，而不是让客户端一直转圈。"""
    monkeypatch.setenv("GATEWAY_PUBLIC_BASE", "https://mcp.example.com")
    monkeypatch.setenv("GATEWAY_UPSTREAM_URL", "http://127.0.0.1:9/mcp")  # 必然连不上
    monkeypatch.setenv("GATEWAY_UPSTREAM_KEY", UPSTREAM_KEY)
    monkeypatch.setenv("GATEWAY_ADMIN_PASSWORD", "hunter2")
    monkeypatch.setenv("GATEWAY_DATABASE_URL", f"sqlite:///{tmp_path}/gw3.sqlite")

    import importlib

    from app import config, store

    config.reset_settings_for_tests()
    store.reset_for_tests()
    from app import main as main_module

    importlib.reload(main_module)
    from fastapi.testclient import TestClient

    with TestClient(main_module.app) as c:
        reg = register(c)
        verifier, challenge = pkce_pair()
        code = authorize_and_consent(
            c, client_id=reg["client_id"], redirect_uri=reg["redirect_uris"][0],
            challenge=challenge,
        )
        token = get_token(
            c, client_id=reg["client_id"], client_secret=reg["client_secret"],
            code=code, verifier=verifier, redirect_uri=reg["redirect_uris"][0],
        ).json()["access_token"]
        r = c.post(
            "/mcp", json={"jsonrpc": "2.0", "method": "initialize", "id": 1},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r.status_code == 502
        assert r.json()["error"] == "upstream_unreachable"
    store.reset_for_tests()
    config.reset_settings_for_tests()
