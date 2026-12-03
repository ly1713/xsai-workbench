"""上游转发：把 OAuth 保护的 ``/mcp`` 透明地转给 platform-api。

为什么自己写而不是 ``httpx`` 一把梭
----------------------------------
MCP 的 Streamable HTTP 有两种响应：普通 JSON，以及 **SSE 长连接**。后者必须
流式转发——一次性 ``await resp.read()`` 会把流式响应变成「卡住直到结束」，而
MCP 的会话里 SSE 就是常驻的，客户端会一直等到超时。

所以这里用 ``client.stream()`` 逐块转发，并且逐块 flush。

三条要守住的东西
----------------
1. **入站凭证被替换，不是透传。** 客户端拿来的是 OAuth access_token，上游只认
   ``sk-...``。转发时必须**换成**上游 Key，而不是把客户端的令牌原样带过去。
2. **出站方向不能泄漏上游 Key。** 上游若在响应头里回显了什么，也不能原样回给
   客户端。这里按白名单转发响应头。
3. **会话头必须双向透传。** ``Mcp-Session-Id`` 由上游签发、客户端后续请求要带上；
   丢了它，客户端第二步就会被上游当成新会话。
"""

from __future__ import annotations

import logging

import httpx
from starlette.responses import StreamingResponse

logger = logging.getLogger("gateway.proxy")

# 逐跳（hop-by-hop）头：不该被代理转发，RFC 7230 §6.1。
_HOP_BY_HOP = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

# 允许回给客户端的响应头白名单。
# 用白名单而不是黑名单：上游哪天加了新头，黑名单会默认放行，白名单默认拦住。
_PASS_RESPONSE_HEADERS = {
    "content-type",
    "content-length",
    "cache-control",
    "mcp-session-id",
    "mcp-protocol-version",
    "www-authenticate",
    "retry-after",
}


def _filtered_request_headers(headers: dict[str, str], upstream_key: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, value in headers.items():
        low = name.lower()
        if low in _HOP_BY_HOP or low == "host":
            continue
        # 关键：客户端的 OAuth 令牌在这里被丢弃，换成上游 Key。
        if low == "authorization":
            continue
        out[name] = value
    out["Authorization"] = f"Bearer {upstream_key}"
    return out


async def forward(
    *,
    method: str,
    path: str,
    query: str,
    headers: dict[str, str],
    body: bytes,
    upstream_url: str,
    upstream_key: str,
    timeout: float,
    upstream_host: str = "",
) -> StreamingResponse:
    """把一次请求转发到上游并流式回传。"""

    # ``upstream_url`` 已经**包含**端点路径（如 ``http://host:9100/mcp``），所以
    # 这里只接上客户端多出来的子路径，不能把 ``path`` 整段拼上去——否则会变成
    # ``/mcp/mcp``，上游回 404，而客户端只看到「工具调用失败」。
    target = upstream_url.rstrip("/") + path.removeprefix("/mcp")

    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)
    req = client.build_request(
        method,
        target,
        params=query or None,
        headers=_filtered_request_headers(headers, upstream_key),
        content=body or None,
    )
    # ``Host`` 在 ``_filtered_request_headers`` 里被丢掉了（客户端发的是网关自己的
    # 域名，直传上游没意义），于是 httpx 会按 ``target`` 自动填服务名。上游那边
    # 的 DNS-rebinding 白名单只认外部域名，服务名一律 421 —— 必须在这里补回来。
    if upstream_host:
        req.headers["Host"] = upstream_host
    try:
        resp = await client.send(req, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        # 上游不可达时给出可操作的错误，而不是让客户端一直转圈。
        logger.warning("上游不可达：%s（%s）", target, exc)
        from starlette.responses import JSONResponse

        return JSONResponse(
            {
                "error": "upstream_unreachable",
                "error_description": f"网关无法连接到上游 MCP 端点：{exc}",
            },
            status_code=502,
        )

    response_headers = {}
    for name, value in resp.headers.items():
        if name.lower() in _PASS_RESPONSE_HEADERS:
            response_headers[name] = value

    async def body_iter():
        try:
            async for chunk in resp.aiter_raw():
                yield chunk
        finally:
            await resp.aclose()
            await client.aclose()

    return StreamingResponse(
        body_iter(),
        status_code=resp.status_code,
        headers=response_headers,
        media_type=resp.headers.get("content-type"),
    )
