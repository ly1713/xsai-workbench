"""配置：全部来自环境变量（前缀 ``GATEWAY_``），启动时校验，错就拒启。"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """网关配置。

    **启动即校验**：关键配置缺失时宁可起不来，也不要起来之后每个请求都失败——
    后者在 OAuth 链路上的表现是「Gemini 里一直转圈」，错误信息完全指不到原因。
    """

    # --- 必填 ---
    # 对外地址。issuer / 回调 / resource 全由它拼出，且客户端做精确字符串比对。
    public_base: str = ""
    # 上游 MCP 端点。
    upstream_url: str = "http://127.0.0.1:9100/mcp"
    # 网关替客户端持有的那把 API Key。
    upstream_key: str = ""
    # 同意页的管理员密码（明文或 sha256 十六进制二选一）。
    admin_password: str = ""
    admin_password_file: str = ""

    # --- 监听 ---
    host: str = "0.0.0.0"
    port: int = 9300

    # --- 存储 ---
    database_url: str = "sqlite:///./data/gateway.sqlite"

    # --- 时效（秒）---
    code_ttl: int = 300
    access_ttl: int = 3600
    refresh_ttl: int = 30 * 24 * 3600
    consent_ttl: int = 600

    # --- 上游 ---
    upstream_timeout: float = 300.0
    # 转发给上游时用的 ``Host`` 头。留空＝按 ``upstream_url`` 自动填。
    #
    # 几乎总是需要显式写：platform-api 的远程 MCP 端点在 ``/mcp`` 之前先过一层
    # DNS-rebinding 防护（``PLATFORM_MCP_ALLOWED_HOSTS``），它**只认外部域名**。
    # 网关用服务名连上游时，不写这一项就会被自动填成 ``platform-api-mcp:9100``，
    # 上游回 ``421 Invalid Host header`` —— 而 OAuth 握手、同意页、令牌全都成功，
    # 只有工具调用失败，错误信息完全指不到真实原因。
    #
    # 值应当是上游白名单里**已经有的那个外部域名**（如 ``mcp.xsai5.xyz``）。
    # 这样不必为了迁就网关去放宽上游的白名单。
    upstream_host: str = ""

    model_config = SettingsConfigDict(env_prefix="GATEWAY_", env_file=".env", extra="ignore")

    @field_validator("public_base")
    @classmethod
    def _check_base(cls, value: str) -> str:
        value = (value or "").strip().rstrip("/")
        if not value:
            return ""
        if not value.startswith(("http://", "https://")):
            raise ValueError("GATEWAY_PUBLIC_BASE 必须以 http:// 或 https:// 开头")
        # 明确拦下内网地址：这是最常见的配错，见到就直接拒启，别等客户端报
        # 一句指不到原因的「invalid issuer」。
        #
        # 逃生阀 ``GATEWAY_ALLOW_PRIVATE_BASE=1``：本机验收脚本要用 127.0.0.1
        # 真起一个网关跑完整条链。这是显式的知情选择，不是默认放宽。
        host = value.split("://", 1)[1].split("/")[0].split(":")[0]
        allow_private = os.environ.get("GATEWAY_ALLOW_PRIVATE_BASE", "").strip().lower() in (
            "1",
            "true",
            "yes",
        )
        if not allow_private and host in ("127.0.0.1", "localhost", "0.0.0.0", "::1"):
            raise ValueError(
                "GATEWAY_PUBLIC_BASE 不能是内网/回环地址：OAuth 客户端会拿 issuer 做"
                "精确字符串比对，必须是它实际访问你用的那个公网地址"
            )
        return value

    @property
    def issuer(self) -> str:
        """RFC 8414 的 issuer，客户端会逐字符比对。"""
        return self.public_base

    @property
    def mcp_url(self) -> str:
        return f"{self.public_base}/mcp"

    @property
    def secret_key_path(self) -> Path:
        return Path("data/secret.key")

    def password_digest(self) -> str:
        """管理员密码的 sha256 十六进制摘要。

        优先级：环境变量明文 > 环境变量/文件里的摘要 > data/secret.key 里的摘要。
        （后者沿用与 platform-api 相同的「开发兜底」习惯，避免裸机起不来。）
        """
        if self.admin_password:
            return hashlib.sha256(self.admin_password.encode()).hexdigest()
        if self.admin_password_file:
            path = Path(self.admin_password_file)
            if path.exists():
                raw = path.read_text(encoding="utf-8").strip()
                # 允许文件里既放明文也放摘要：64 位十六进制视为已是摘要。
                if len(raw) == 64 and all(c in "0123456789abcdef" for c in raw.lower()):
                    return raw.lower()
                return hashlib.sha256(raw.encode()).hexdigest()
        if self.secret_key_path.exists():
            return self.secret_key_path.read_text(encoding="utf-8").strip()
        return ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings_for_tests() -> None:
    global _settings
    _settings = None


def validate_startup(settings: Settings) -> list[str]:
    """返回启动期致命问题列表；非空则调用方应拒启。"""
    problems: list[str] = []
    if not settings.public_base:
        problems.append("GATEWAY_PUBLIC_BASE 未配置：OAuth 的 issuer 拼不出来")
    if not settings.upstream_url:
        problems.append("GATEWAY_UPSTREAM_URL 未配置")
    if not settings.upstream_key:
        problems.append("GATEWAY_UPSTREAM_KEY 未配置：网关没有凭证去访问上游 /mcp")
    if not settings.password_digest():
        problems.append(
            "管理员密码未配置：同意页无法确认授权人（设 GATEWAY_ADMIN_PASSWORD，"
            "或把 sha256 摘要写进 GATEWAY_ADMIN_PASSWORD_FILE）"
        )
    return problems


def new_secret() -> bytes:
    """进程级随机密钥，用于同意页 ticket 的签名。"""
    return secrets.token_bytes(32)


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")
