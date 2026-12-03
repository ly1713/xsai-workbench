"""测试夹具：每个用例一个全新的内存库 + 独立配置。"""

from __future__ import annotations

import importlib

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("GATEWAY_PUBLIC_BASE", "https://mcp.example.com")
    monkeypatch.setenv("GATEWAY_UPSTREAM_URL", "http://127.0.0.1:9999/mcp")
    monkeypatch.setenv("GATEWAY_UPSTREAM_KEY", "sk-upstream-test")
    monkeypatch.setenv("GATEWAY_ADMIN_PASSWORD", "hunter2")
    monkeypatch.setenv("GATEWAY_DATABASE_URL", f"sqlite:///{tmp_path}/gw.sqlite")
    monkeypatch.setenv("GATEWAY_ACCESS_TTL", "3600")

    from app import config, store

    config.reset_settings_for_tests()
    store.reset_for_tests()

    # 重新导入 main，让 lifespan 用新配置跑一遍。
    from app import main as main_module

    importlib.reload(main_module)

    with TestClient(main_module.app) as c:
        yield c

    store.reset_for_tests()
    config.reset_settings_for_tests()


def register(client, name="Gemini", redirect="https://gemini.example.com/cb"):
    r = client.post(
        "/register",
        json={
            "client_name": name,
            "redirect_uris": [redirect],
            "token_endpoint_auth_method": "client_secret_post",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def pkce_pair():
    """生成一对 PKCE verifier/challenge（S256）。"""
    import base64
    import hashlib
    import secrets

    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
    return verifier, challenge


def authorize_and_consent(client, *, client_id, redirect_uri, challenge, scope="mcp",
                          password="hunter2", state="xyz"):
    """走完 /authorize → 同意页 → 回调，返回授权码。"""
    r = client.get(
        "/authorize",
        params={
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": scope,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert r.status_code == 200, r.text
    # 从同意页表单里抓 ticket（页面是服务端渲染的，不用去猜）。
    import re

    m = re.search(r'name="ticket" value="([^"]+)"', r.text)
    assert m, "同意页没有 ticket"
    ticket = m.group(1)

    r2 = client.post(
        "/oauth/consent",
        data={"ticket": ticket, "password": password, "decision": "approve"},
        follow_redirects=False,
    )
    assert r2.status_code == 302, r2.text
    loc = r2.headers["location"]
    import urllib.parse

    q = urllib.parse.parse_qs(urllib.parse.urlparse(loc).query)
    assert "code" in q, loc
    return q["code"][0]


def get_token(client, *, client_id, client_secret, code, verifier, redirect_uri):
    return client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
    )
