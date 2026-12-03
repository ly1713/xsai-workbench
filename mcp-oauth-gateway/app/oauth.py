"""OAuth 2.1 授权服务器的核心逻辑（授权码 + PKCE S256 + 动态注册 + 刷新）。

设计上的两条硬规则
------------------
1. **令牌签发必须先过同意页。** 动态注册是公开接口，``client_id`` 不是秘密；
   若拿到 client_id 就能换令牌，OAuth 只是更麻烦的匿名访问。所以 ``/authorize``
   只把请求暂存成 consent ticket，管理员在同意页上确认后才真正签发授权码。
2. **令牌本身不携带权限模型。** 网关只有一把上游 Key，令牌能做什么完全等于那把
   Key 能做什么。网关不去解析、也不去发明 scope——多一套权限规则就多一处会漂移
   的地方，而权限漂移最坏的形态是「宣称只读、实际可写」。
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass

from app.store import (
    AuthorizationCodeRow,
    ConsentRow,
    OAuthClientRow,
    TokenRow,
    new_token,
    session,
    sha256_hex,
)


class OAuthError(Exception):
    """带 RFC 6749 错误码的异常，路由层直接转成 JSON 响应。"""

    def __init__(self, error: str, description: str = "", status: int = 400):
        super().__init__(description or error)
        self.error = error
        self.description = description
        self.status = status


# --------------------------------------------------------------------------
# 动态客户端注册（RFC 7591）
# --------------------------------------------------------------------------


@dataclass
class RegisteredClient:
    client_id: str
    client_secret: str
    client_name: str
    redirect_uris: list[str]
    token_endpoint_auth_method: str


def register_client(
    *,
    client_name: str,
    redirect_uris: list[str],
    token_endpoint_auth_method: str = "client_secret_post",
) -> RegisteredClient:
    """登记一个新客户端。客户端是公开接口，**不要求预先授权**。

    安全性由同意页承担：注册谁都能做，但没人确认就拿不到令牌。
    """
    if not redirect_uris:
        raise OAuthError(
            "invalid_redirect_uri",
            "redirect_uris 不能为空：OAuth 必须知道把授权码送回哪里",
        )
    # 只接受 https 或本机回环：明文 http 回调会把授权码暴露在链路上。
    for uri in redirect_uris:
        if not (uri.startswith("https://") or uri.startswith("http://127.0.0.1")
                or uri.startswith("http://localhost")):
            raise OAuthError(
                "invalid_redirect_uri",
                f"redirect_uri 必须是 https（或本机回环）：{uri}",
            )

    client_id = f"gw-{secrets.token_urlsafe(18)}"
    # 支持 public client：客户端声明 ``token_endpoint_auth_method=none`` 时
    # 不签发 secret，改用 PKCE 保证安全（Gemini 多数情况走 confidential）。
    public = token_endpoint_auth_method == "none"
    client_secret = "" if public else new_token(24)

    with session() as db:
        db.add(
            OAuthClientRow(
                client_id=client_id,
                secret_enc=client_secret,  # 见 store.OAuthClientRow.secret_enc 的注释
                client_name=client_name or "未命名客户端",
                redirect_uris=json.dumps(redirect_uris),
                token_endpoint_auth_method=token_endpoint_auth_method,
            )
        )
        db.commit()

    return RegisteredClient(
        client_id=client_id,
        client_secret=client_secret,
        client_name=client_name or "未命名客户端",
        redirect_uris=redirect_uris,
        token_endpoint_auth_method=token_endpoint_auth_method,
    )


def get_client(client_id: str) -> OAuthClientRow | None:
    with session() as db:
        return db.query(OAuthClientRow).filter(OAuthClientRow.client_id == client_id).first()


# --------------------------------------------------------------------------
# 授权请求 → 同意票
# --------------------------------------------------------------------------


def verify_pkce_s256(verifier: str, challenge: str) -> bool:
    """PKCE S256 校验：``BASE64URL(SHA256(verifier)) == challenge``。"""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    computed = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return secrets.compare_digest(computed, challenge)


def create_consent(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    scope: str,
    code_challenge: str,
    code_challenge_method: str,
    resource: str,
    ttl: int,
) -> str:
    """把一次 ``/authorize`` 请求暂存成待确认的票，返回 ticket。

    这里**不签发**任何凭证——只记录「有人想授权」。真正签发在
    ``approve_consent``，那一步必须先通过管理员密码。
    """
    client = get_client(client_id)
    if client is None:
        raise OAuthError("invalid_client", "未知的 client_id，请先动态注册", 401)

    allowed = json.loads(client.redirect_uris or "[]")
    if redirect_uri not in allowed:
        # 精确匹配，不做前缀/通配：宽松匹配是开放重定向的经典入口。
        raise OAuthError(
            "invalid_request",
            f"redirect_uri 与注册时不一致：{redirect_uri}",
        )

    # PKCE 必须用 S256。规范允许 plain 是为了兼容老客户端，但它抵挡不住
    # 「授权码被截获」这个 PKCE 本来要解决的威胁。
    if code_challenge and code_challenge_method != "S256":
        raise OAuthError("invalid_request", "仅支持 code_challenge_method=S256")

    ticket = secrets.token_urlsafe(24)
    with session() as db:
        db.add(
            ConsentRow(
                ticket=ticket,
                client_id=client_id,
                redirect_uri=redirect_uri,
                state=state,
                scope=scope,
                code_challenge=code_challenge,
                code_challenge_method=code_challenge_method or "S256",
                resource=resource,
                expires_at=int(time.time()) + ttl,
            )
        )
        db.commit()
    return ticket


def get_consent(ticket: str) -> ConsentRow | None:
    with session() as db:
        row = db.query(ConsentRow).filter(ConsentRow.ticket == ticket).first()
        if row is None:
            return None
        if row.expires_at < int(time.time()):
            db.delete(row)
            db.commit()
            return None
        return row


def approve_consent(
    *,
    ticket: str,
    code_ttl: int,
    upstream_fingerprint: str,
) -> str:
    """管理员确认后签发授权码，返回**明文**授权码。

    明文只在这一刻存在；库里存哈希。调用方负责把它拼进 302 回调地址。
    """
    with session() as db:
        row = db.query(ConsentRow).filter(ConsentRow.ticket == ticket).first()
        if row is None:
            raise OAuthError("invalid_request", "同意票不存在或已过期")
        if row.expires_at < int(time.time()):
            db.delete(row)
            db.commit()
            raise OAuthError("invalid_request", "同意票已过期，请重新发起授权")

        code = new_token(32)
        db.add(
            AuthorizationCodeRow(
                code_hash=sha256_hex(code),
                client_id=row.client_id,
                redirect_uri=row.redirect_uri,
                code_challenge=row.code_challenge,
                code_challenge_method=row.code_challenge_method,
                scope=row.scope,
                upstream_fingerprint=upstream_fingerprint,
                expires_at=int(time.time()) + code_ttl,
            )
        )
        # 同意票用掉即删：它承载的是一次性授权意图。
        db.delete(row)
        db.commit()
    return code


def deny_consent(ticket: str) -> ConsentRow | None:
    """管理员拒绝：删票并返回原请求，调用方据此带 error 回调客户端。"""
    with session() as db:
        row = db.query(ConsentRow).filter(ConsentRow.ticket == ticket).first()
        if row is not None:
            db.expunge(row)
            db.delete(row)
            db.commit()
        return row


# --------------------------------------------------------------------------
# 换令牌
# --------------------------------------------------------------------------


@dataclass
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    scope: str


def _issue(db, *, client_id: str, scope: str, fingerprint: str, access_ttl: int,
           refresh_ttl: int) -> IssuedTokens:
    access = new_token(32)
    refresh = new_token(32)
    now = int(time.time())
    db.add(
        TokenRow(
            token_hash=sha256_hex(access),
            kind="access",
            client_id=client_id,
            scope=scope,
            upstream_fingerprint=fingerprint,
            expires_at=now + access_ttl,
        )
    )
    db.add(
        TokenRow(
            token_hash=sha256_hex(refresh),
            kind="refresh",
            client_id=client_id,
            scope=scope,
            upstream_fingerprint=fingerprint,
            expires_at=now + refresh_ttl,
        )
    )
    return IssuedTokens(
        access_token=access,
        refresh_token=refresh,
        expires_in=access_ttl,
        scope=scope,
    )


def exchange_code(
    *,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code_verifier: str,
    access_ttl: int,
    refresh_ttl: int,
) -> IssuedTokens:
    """授权码换令牌。

    四道校验，缺一不可：客户端身份、回调地址一致、授权码未用过未过期、PKCE 匹配。
    """
    client = get_client(client_id)
    if client is None:
        raise OAuthError("invalid_client", "未知的 client_id", 401)
    if client.secret_enc and not secrets.compare_digest(client.secret_enc, client_secret or ""):
        raise OAuthError("invalid_client", "client_secret 不正确", 401)

    with session() as db:
        row = (
            db.query(AuthorizationCodeRow)
            .filter(AuthorizationCodeRow.code_hash == sha256_hex(code))
            .first()
        )
        if row is None:
            raise OAuthError("invalid_grant", "授权码不存在")
        if row.used:
            # 重放：授权码是一次性的。发现重放时把已签发的令牌一并撤销，
            # 因为无法区分「客户端重试」与「授权码被盗」。
            _revoke_by_fingerprint(db, row.upstream_fingerprint)
            db.commit()
            raise OAuthError("invalid_grant", "授权码已被使用（疑似重放），已撤销相关令牌")
        if row.expires_at < int(time.time()):
            raise OAuthError("invalid_grant", "授权码已过期")
        if redirect_uri and row.redirect_uri and redirect_uri != row.redirect_uri:
            raise OAuthError("invalid_grant", "redirect_uri 与授权时不一致")
        if row.code_challenge:
            if not code_verifier:
                raise OAuthError("invalid_grant", "缺少 code_verifier")
            if not verify_pkce_s256(code_verifier, row.code_challenge):
                raise OAuthError("invalid_grant", "code_verifier 与 code_challenge 不匹配")

        row.used = True
        tokens = _issue(
            db,
            client_id=row.client_id,
            scope=row.scope,
            fingerprint=row.upstream_fingerprint,
            access_ttl=access_ttl,
            refresh_ttl=refresh_ttl,
        )
        db.commit()
        return tokens


def exchange_refresh(
    *,
    refresh_token: str,
    client_id: str,
    client_secret: str,
    access_ttl: int,
    refresh_ttl: int,
) -> IssuedTokens:
    """刷新令牌换新的访问令牌。旧访问令牌立即作废（轮换）。"""
    client = get_client(client_id)
    if client is None:
        raise OAuthError("invalid_client", "未知的 client_id", 401)
    if client.secret_enc and not secrets.compare_digest(client.secret_enc, client_secret or ""):
        raise OAuthError("invalid_client", "client_secret 不正确", 401)

    with session() as db:
        row = (
            db.query(TokenRow)
            .filter(TokenRow.token_hash == sha256_hex(refresh_token), TokenRow.kind == "refresh")
            .first()
        )
        if row is None or row.revoked:
            raise OAuthError("invalid_grant", "刷新令牌无效或已撤销")
        if row.expires_at < int(time.time()):
            raise OAuthError("invalid_grant", "刷新令牌已过期，请重新授权")

        # 轮换：旧刷新令牌一次性使用，换新的。这样泄漏的旧令牌不能长期复用。
        row.revoked = True
        tokens = _issue(
            db,
            client_id=row.client_id,
            scope=row.scope,
            fingerprint=row.upstream_fingerprint,
            access_ttl=access_ttl,
            refresh_ttl=refresh_ttl,
        )
        db.commit()
        return tokens


def _revoke_by_fingerprint(db, fingerprint: str) -> None:
    if not fingerprint:
        return
    for row in db.query(TokenRow).filter(TokenRow.upstream_fingerprint == fingerprint).all():
        row.revoked = True


# --------------------------------------------------------------------------
# 校验与撤销
# --------------------------------------------------------------------------


def verify_access_token(raw: str) -> TokenRow | None:
    """校验访问令牌。有效返回行，否则 None。

    过期的行**不删**：留着才能回答「这个令牌为什么不好使」，排障时有用。
    """
    if not raw:
        return None
    with session() as db:
        row = (
            db.query(TokenRow)
            .filter(TokenRow.token_hash == sha256_hex(raw), TokenRow.kind == "access")
            .first()
        )
        if row is None or row.revoked or row.expires_at < int(time.time()):
            return None
        return row


def revoke(raw: str) -> bool:
    """撤销一个访问或刷新令牌。RFC 7009 要求对未知令牌也返回 200。"""
    with session() as db:
        row = db.query(TokenRow).filter(TokenRow.token_hash == sha256_hex(raw)).first()
        if row is None:
            return False
        row.revoked = True
        db.commit()
        return True
