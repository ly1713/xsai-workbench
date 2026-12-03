"""网关主应用：对外演 OAuth 授权服务器，对内转发到 platform-api 的 /mcp。

路由分工
--------
* ``/.well-known/*`` 两份元数据 —— 客户端发现入口，**不需要鉴权**（规范要求）。
* ``/register`` —— 动态注册，公开接口，安全性由同意页承担。
* ``/authorize`` —— 只暂存请求、跳同意页，**不签发**任何凭证。
* ``/oauth/consent`` —— 管理员输密码确认，通过后才签发授权码。
* ``/token`` / ``/revoke`` —— 标准令牌端点。
* ``/mcp`` —— 唯一受保护的业务端点：先验 OAuth 令牌，再换成上游 Key 转发。
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
from contextlib import asynccontextmanager
from urllib.parse import urlencode

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app import oauth, store
from app.config import get_settings, validate_startup
from app.consent_page import render_consent_page
from app.proxy import forward

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("gateway")


def _fingerprint(key: str) -> str:
    """上游 Key 的指纹（不可逆），只用于审计「这次授权用了哪把 Key」。

    绝不把 Key 明文写进任何持久化字段：网关自己也不该成为凭证的另一个副本。
    """
    return hashlib.sha256(key.encode()).hexdigest()[:16] if key else ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    problems = validate_startup(settings)
    if problems:
        # 宁可起不来，也不要「起来了但每个请求都失败」——后者在 Gemini 里
        # 只表现为一直转圈，错误信息指不到原因。
        for p in problems:
            logger.error("配置错误：%s", p)
        raise RuntimeError("网关配置不完整：" + "；".join(problems))

    store.configure(settings.database_url)
    logger.info("网关就绪：issuer=%s 上游=%s", settings.issuer, settings.upstream_url)
    if not settings.public_base.startswith("https://"):
        logger.warning(
            "GATEWAY_PUBLIC_BASE 不是 https：OAuth 令牌在 URL 与请求头里传输，"
            "明文 HTTP 等于公开凭证。仅本机调试可以忽略这条。"
        )
    yield


app = FastAPI(title="MCP OAuth Gateway", lifespan=lifespan, docs_url=None, redoc_url=None)


# --------------------------------------------------------------------------
# 元数据（RFC 8414 / RFC 9728）
# --------------------------------------------------------------------------


@app.get("/.well-known/oauth-authorization-server")
async def authorization_server_metadata():
    s = get_settings()
    return {
        "issuer": s.issuer,
        "authorization_endpoint": f"{s.public_base}/authorize",
        "token_endpoint": f"{s.public_base}/token",
        "registration_endpoint": f"{s.public_base}/register",
        "revocation_endpoint": f"{s.public_base}/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["client_secret_post", "client_secret_basic", "none"],
        "scopes_supported": ["mcp"],
    }


@app.get("/.well-known/oauth-protected-resource")
@app.get("/.well-known/oauth-protected-resource/mcp")
async def protected_resource_metadata():
    s = get_settings()
    return {
        "resource": s.mcp_url,
        "authorization_servers": [s.issuer],
        "scopes_supported": ["mcp"],
        "bearer_methods_supported": ["header"],
    }


# --------------------------------------------------------------------------
# 动态注册
# --------------------------------------------------------------------------


@app.post("/register")
async def register(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        client = await run_in_threadpool(
            oauth.register_client,
            client_name=str(body.get("client_name") or "未命名客户端"),
            redirect_uris=[str(u) for u in (body.get("redirect_uris") or [])],
            token_endpoint_auth_method=str(
                body.get("token_endpoint_auth_method") or "client_secret_post"
            ),
        )
    except oauth.OAuthError as exc:
        return JSONResponse(
            {"error": exc.error, "error_description": exc.description}, status_code=exc.status
        )

    payload = {
        "client_id": client.client_id,
        "client_name": client.client_name,
        "redirect_uris": client.redirect_uris,
        "grant_types": ["authorization_code", "refresh_token"],
        "response_types": ["code"],
        "token_endpoint_auth_method": client.token_endpoint_auth_method,
    }
    if client.client_secret:
        payload["client_secret"] = client.client_secret
        payload["client_secret_expires_at"] = 0
    return JSONResponse(payload, status_code=201)


# --------------------------------------------------------------------------
# 授权
# --------------------------------------------------------------------------


@app.get("/authorize")
async def authorize(request: Request):
    """暂存授权请求并跳同意页。**这里不签发任何凭证。**"""
    s = get_settings()
    q = request.query_params
    client_id = q.get("client_id", "")
    redirect_uri = q.get("redirect_uri", "")
    scope = q.get("scope", "")

    try:
        ticket = await run_in_threadpool(
            oauth.create_consent,
            client_id=client_id,
            redirect_uri=redirect_uri,
            state=q.get("state", ""),
            scope=scope,
            code_challenge=q.get("code_challenge", ""),
            code_challenge_method=q.get("code_challenge_method", "S256"),
            resource=q.get("resource", ""),
            ttl=s.consent_ttl,
        )
    except oauth.OAuthError as exc:
        return JSONResponse(
            {"error": exc.error, "error_description": exc.description}, status_code=exc.status
        )

    client = await run_in_threadpool(oauth.get_client, client_id)
    return HTMLResponse(
        render_consent_page(
            ticket=ticket,
            client_name=(client.client_name if client else client_id),
            client_id=client_id,
            scope=scope,
            redirect_uri=redirect_uri,
        )
    )


def _callback(redirect_uri: str, params: dict[str, str]) -> RedirectResponse:
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(f"{redirect_uri}{sep}{urlencode(params)}", status_code=302)


@app.post("/oauth/consent")
async def consent(
    request: Request,
    ticket: str = Form(...),
    password: str = Form(""),
    decision: str = Form("deny"),
):
    s = get_settings()
    row = await run_in_threadpool(oauth.get_consent, ticket)
    if row is None:
        return HTMLResponse(
            render_consent_page(
                ticket="", client_name="", client_id="", scope="", redirect_uri="",
                error="这次授权请求已过期或不存在，请回到应用重新发起。",
            ),
            status_code=400,
        )

    if decision != "approve":
        await run_in_threadpool(oauth.deny_consent, ticket)
        return _callback(
            row.redirect_uri,
            {"error": "access_denied", "state": row.state} if row.state
            else {"error": "access_denied"},
        )

    expected = s.password_digest()
    given = hashlib.sha256(password.encode()).hexdigest()
    if not expected or not secrets.compare_digest(expected, given):
        client = await run_in_threadpool(oauth.get_client, row.client_id)
        return HTMLResponse(
            render_consent_page(
                ticket=ticket,
                client_name=(client.client_name if client else row.client_id),
                client_id=row.client_id,
                scope=row.scope,
                redirect_uri=row.redirect_uri,
                error="管理员密码不正确。",
            ),
            status_code=401,
        )

    code = await run_in_threadpool(
        oauth.approve_consent,
        ticket=ticket,
        code_ttl=s.code_ttl,
        upstream_fingerprint=_fingerprint(s.upstream_key),
    )
    params = {"code": code}
    if row.state:
        params["state"] = row.state
    return _callback(row.redirect_uri, params)


# --------------------------------------------------------------------------
# 令牌
# --------------------------------------------------------------------------


def _client_credentials(request: Request, form: dict[str, str]) -> tuple[str, str]:
    """取客户端凭证：优先 HTTP Basic，其次表单字段（两者都是规范允许的）。"""
    client_id = form.get("client_id", "")
    client_secret = form.get("client_secret", "")
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("basic "):
        import base64

        try:
            raw = base64.b64decode(auth.split(" ", 1)[1]).decode()
            cid, _, csec = raw.partition(":")
            client_id = client_id or cid
            client_secret = client_secret or csec
        except Exception:
            pass
    return client_id, client_secret


@app.post("/token")
async def token(request: Request):
    s = get_settings()
    form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
    grant = form.get("grant_type", "")
    client_id, client_secret = _client_credentials(request, form)

    try:
        if grant == "authorization_code":
            issued = await run_in_threadpool(
                oauth.exchange_code,
                code=form.get("code", ""),
                client_id=client_id,
                client_secret=client_secret,
                redirect_uri=form.get("redirect_uri", ""),
                code_verifier=form.get("code_verifier", ""),
                access_ttl=s.access_ttl,
                refresh_ttl=s.refresh_ttl,
            )
        elif grant == "refresh_token":
            issued = await run_in_threadpool(
                oauth.exchange_refresh,
                refresh_token=form.get("refresh_token", ""),
                client_id=client_id,
                client_secret=client_secret,
                access_ttl=s.access_ttl,
                refresh_ttl=s.refresh_ttl,
            )
        else:
            return JSONResponse(
                {"error": "unsupported_grant_type", "error_description": f"不支持 {grant}"},
                status_code=400,
            )
    except oauth.OAuthError as exc:
        return JSONResponse(
            {"error": exc.error, "error_description": exc.description}, status_code=exc.status
        )

    return JSONResponse(
        {
            "access_token": issued.access_token,
            "token_type": "Bearer",
            "expires_in": issued.expires_in,
            "refresh_token": issued.refresh_token,
            "scope": issued.scope or "mcp",
        }
    )


@app.post("/revoke")
async def revoke(request: Request):
    form = {k: v for k, v in (await request.form()).items() if isinstance(v, str)}
    raw = form.get("token", "")
    if raw:
        await run_in_threadpool(oauth.revoke, raw)
    # RFC 7009：未知令牌也返回 200，避免成为令牌探测接口。
    return JSONResponse({})


# --------------------------------------------------------------------------
# 受保护的 MCP 转发
# --------------------------------------------------------------------------


async def _unauthorized(description: str) -> JSONResponse:
    s = get_settings()
    resp = JSONResponse(
        {"error": "invalid_token", "error_description": description},
        status_code=401,
    )
    # 401 必须带 WWW-Authenticate 并指向资源元数据，客户端才知道去哪里授权。
    resp.headers["WWW-Authenticate"] = (
        f'Bearer realm="mcp", resource_metadata="{s.public_base}/.well-known/oauth-protected-resource"'
    )
    return resp


@app.api_route("/mcp", methods=["GET", "POST", "DELETE", "OPTIONS"])
@app.api_route("/mcp/{rest:path}", methods=["GET", "POST", "DELETE", "OPTIONS"])
async def mcp_endpoint(request: Request, rest: str = ""):
    s = get_settings()

    auth = request.headers.get("Authorization", "")
    raw = auth.removeprefix("Bearer ").strip() if auth.lower().startswith("bearer ") else ""
    if not raw:
        return await _unauthorized("缺少访问令牌，请先走 OAuth 授权")

    row = await run_in_threadpool(oauth.verify_access_token, raw)
    if row is None:
        return await _unauthorized("访问令牌无效、已撤销或已过期")

    path = "/mcp" + (f"/{rest}" if rest else "")
    body = await request.body()
    return await forward(
        method=request.method,
        path=path,
        query=request.url.query,
        headers=dict(request.headers),
        body=body,
        upstream_url=s.upstream_url,
        upstream_key=s.upstream_key,
        timeout=s.upstream_timeout,
        upstream_host=s.upstream_host,
    )


@app.get("/healthz")
async def healthz():
    """存活探针。**不回显任何配置值**——健康检查接口常常暴露在公网上。"""
    s = get_settings()
    return {
        "status": "ok",
        "upstream_configured": bool(s.upstream_url),
        "upstream_key_configured": bool(s.upstream_key),
        "time": int(time.time()),
    }
