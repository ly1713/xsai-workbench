"""存储层：授权码 / 令牌 / 客户端 / 同意票，全部落库。

为什么不放内存：OAuth 是一次跨越多个请求、也可能跨越几分钟的流程（注册 → 授权
→ 同意 → 换令牌）。放内存意味着重启或多副本时「换了个实例就失败」，而这类失败在
客户端侧只表现为「授权失败」，排查成本极高。落库的代价是每个请求多一次查询，
在这个量级完全可接受。

**令牌与授权码只存 sha256 哈希**，明文仅在签发那一刻返回一次——与 platform-api
的 API Key 同一条原则：数据库泄露不应等于凭证泄露。

唯一例外是 OAuth client secret，原因见 ``OAuthClientRow.secret_enc`` 的注释。
"""

from __future__ import annotations

import hashlib
import secrets
import time
from pathlib import Path

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


def sha256_hex(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def new_token(nbytes: int = 32) -> str:
    """URL 安全的随机令牌明文。"""
    return secrets.token_urlsafe(nbytes)


class OAuthClientRow(Base):
    """动态注册出来的客户端（RFC 7591）。

    ``secret_enc`` 存的是 **client secret 明文**，与令牌的处理原则不同——
    这里是有意的：客户端在**每次**换令牌时都要把 secret 发过来，网关必须能拿到
    原文比对；而客户端注册是由管理员在同意页确认过的，它本身不是用户凭证。
    即便如此，它仍然只在网关自己的库里，不外泄、不进日志。
    """

    __tablename__ = "oauth_client"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    secret_enc: Mapped[str] = mapped_column(String(256), default="")
    client_name: Mapped[str] = mapped_column(String(256), default="")
    redirect_uris: Mapped[str] = mapped_column(Text, default="")  # JSON 数组
    grant_types: Mapped[str] = mapped_column(String(256), default="authorization_code,refresh_token")
    token_endpoint_auth_method: Mapped[str] = mapped_column(String(64), default="client_secret_post")
    created_at: Mapped[int] = mapped_column(Integer, default=lambda: int(time.time()))


class AuthorizationCodeRow(Base):
    """授权码。**只存哈希**，明文只在 302 回调那一刻出现在 URL 里一次。"""

    __tablename__ = "oauth_authorization_code"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(128), index=True)
    redirect_uri: Mapped[str] = mapped_column(Text, default="")
    code_challenge: Mapped[str] = mapped_column(String(128), default="")
    code_challenge_method: Mapped[str] = mapped_column(String(16), default="S256")
    scope: Mapped[str] = mapped_column(String(256), default="")
    # 本次授权实际指向的那把上游 Key 的「标识」（不存 Key 明文）。
    # 网关只有一把上游 Key，所以这里记的是它的指纹，用于审计「这次授权用了哪把」。
    upstream_fingerprint: Mapped[str] = mapped_column(String(32), default="")
    expires_at: Mapped[int] = mapped_column(Integer, index=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class TokenRow(Base):
    """访问/刷新令牌。**只存哈希**。"""

    __tablename__ = "oauth_token"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="access")  # access / refresh
    client_id: Mapped[str] = mapped_column(String(128), index=True)
    scope: Mapped[str] = mapped_column(String(256), default="")
    upstream_fingerprint: Mapped[str] = mapped_column(String(32), default="")
    expires_at: Mapped[int] = mapped_column(Integer, index=True)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[int] = mapped_column(Integer, default=lambda: int(time.time()))


class ConsentRow(Base):
    """``/authorize`` 暂存下来的授权请求，等管理员在同意页上确认。

    为什么需要它：动态注册是公开接口，``client_id`` 不是秘密。如果拿到 client_id
    就能直接换令牌，OAuth 只是个更麻烦的匿名访问。所以授权必须先经过「管理员本人
    点一下」，这一行就是那个待确认的状态。
    """

    __tablename__ = "oauth_consent"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    client_id: Mapped[str] = mapped_column(String(128))
    redirect_uri: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(512), default="")
    scope: Mapped[str] = mapped_column(String(256), default="")
    code_challenge: Mapped[str] = mapped_column(String(128), default="")
    code_challenge_method: Mapped[str] = mapped_column(String(16), default="S256")
    resource: Mapped[str] = mapped_column(String(512), default="")
    expires_at: Mapped[int] = mapped_column(Integer, index=True)


_engine = None
_Session = None


def configure(database_url: str):
    """初始化引擎。SQLite 需要先把目录建出来，否则 sqlite3 会直接报路径不存在。"""
    global _engine, _Session
    if database_url.startswith("sqlite:///"):
        path = database_url.removeprefix("sqlite:///")
        if path and not path.startswith(":memory:"):
            Path(path).parent.mkdir(parents=True, exist_ok=True)
    _engine = create_engine(database_url, future=True, pool_pre_ping=True)
    _Session = sessionmaker(bind=_engine, expire_on_commit=False, future=True)
    Base.metadata.create_all(_engine)
    return _engine


def session() -> Session:
    if _Session is None:
        raise RuntimeError("存储未初始化：请先调用 store.configure()")
    return _Session()


def reset_for_tests() -> None:
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _Session = None
