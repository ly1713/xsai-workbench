"""OAuth 协议本身的测试：注册、授权、同意、换令牌、刷新、撤销。"""

from __future__ import annotations

from tests.conftest import (
    authorize_and_consent,
    get_token,
    pkce_pair,
    register,
)


def test_metadata_advertises_required_endpoints(client):
    """客户端靠这两份元数据发现入口，缺一项就走不下去。"""
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["issuer"] == "https://mcp.example.com"
    assert meta["authorization_endpoint"].endswith("/authorize")
    assert meta["token_endpoint"].endswith("/token")
    assert meta["registration_endpoint"].endswith("/register")
    assert "S256" in meta["code_challenge_methods_supported"]

    res = client.get("/.well-known/oauth-protected-resource").json()
    assert res["resource"] == "https://mcp.example.com/mcp"
    assert res["authorization_servers"] == ["https://mcp.example.com"]


def test_issuer_exactly_matches_public_base(client):
    """客户端对 issuer 做精确字符串比对，这是最容易配错的一项。

    断言的是「逐字符相等」，不是「包含」——差一个尾斜杠就会让客户端报
    invalid issuer，而那条错误信息指不到配置。
    """
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["issuer"] == "https://mcp.example.com"
    assert not meta["issuer"].endswith("/")


def test_dynamic_registration_returns_client_credentials(client):
    data = register(client)
    assert data["client_id"].startswith("gw-")
    assert data["client_secret"]
    assert data["redirect_uris"] == ["https://gemini.example.com/cb"]


def test_registration_rejects_plain_http_redirect(client):
    """明文 http 回调会把授权码暴露在链路上。"""
    r = client.post(
        "/register",
        json={"client_name": "bad", "redirect_uris": ["http://evil.example.com/cb"]},
    )
    assert r.status_code == 400
    assert r.json()["error"] == "invalid_redirect_uri"


def test_full_authorization_code_flow(client):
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
    body = r.json()
    assert body["token_type"] == "Bearer"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["expires_in"] == 3600


def test_authorize_does_not_issue_code_without_consent(client):
    """这是整个设计的安全支点。

    动态注册是公开的，所以「拿到 client_id 就能换令牌」等于匿名访问。断言：
    光打 /authorize 只得到一张同意页，**拿不到**授权码。
    """
    c = register(client)
    _, challenge = pkce_pair()
    r = client.get(
        "/authorize",
        params={
            "client_id": c["client_id"],
            "redirect_uri": c["redirect_uris"][0],
            "response_type": "code",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert "code=" not in r.text
    assert "同意并授权" in r.text


def test_wrong_admin_password_does_not_issue_code(client):
    c = register(client)
    _, challenge = pkce_pair()
    import re

    page = client.get(
        "/authorize",
        params={
            "client_id": c["client_id"],
            "redirect_uri": c["redirect_uris"][0],
            "response_type": "code",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
    )
    ticket = re.search(r'name="ticket" value="([^"]+)"', page.text).group(1)
    r = client.post(
        "/oauth/consent",
        data={"ticket": ticket, "password": "wrong", "decision": "approve"},
        follow_redirects=False,
    )
    assert r.status_code == 401
    assert "code=" not in r.text


def test_deny_redirects_with_access_denied(client):
    c = register(client)
    _, challenge = pkce_pair()
    import re

    page = client.get(
        "/authorize",
        params={
            "client_id": c["client_id"],
            "redirect_uri": c["redirect_uris"][0],
            "response_type": "code",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "abc",
        },
    )
    ticket = re.search(r'name="ticket" value="([^"]+)"', page.text).group(1)
    r = client.post(
        "/oauth/consent",
        data={"ticket": ticket, "password": "hunter2", "decision": "deny"},
        follow_redirects=False,
    )
    assert r.status_code == 302
    assert "error=access_denied" in r.headers["location"]
    assert "state=abc" in r.headers["location"]


def test_pkce_mismatch_is_rejected(client):
    """没有这道校验，截获授权码就能换令牌，PKCE 等于没做。"""
    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    r = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier="wrong-verifier-value-that-is-long-enough-for-pkce",
        redirect_uri=c["redirect_uris"][0],
    )
    assert r.status_code == 400
    assert r.json()["error"] == "invalid_grant"


def test_auth_code_is_single_use(client):
    """授权码重放必须失败——否则泄漏的码能反复换令牌。"""
    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    first = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    )
    assert first.status_code == 200
    second = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    )
    assert second.status_code == 400
    assert second.json()["error"] == "invalid_grant"


def test_wrong_client_secret_rejected(client):
    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    r = get_token(
        client, client_id=c["client_id"], client_secret="not-the-secret",
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    )
    assert r.status_code == 401
    assert r.json()["error"] == "invalid_client"


def test_redirect_uri_must_match_registered_exactly(client):
    """宽松匹配是开放重定向的经典入口，所以要求精确相等。"""
    c = register(client)
    _, challenge = pkce_pair()
    r = client.get(
        "/authorize",
        params={
            "client_id": c["client_id"],
            "redirect_uri": "https://gemini.example.com/cb?evil=1",
            "response_type": "code",
            "scope": "mcp",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert r.status_code == 400
    assert r.json()["error"] == "invalid_request"


def test_refresh_rotates_and_invalidates_old_token(client):
    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    tokens = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    ).json()

    r = client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": c["client_id"],
            "client_secret": c["client_secret"],
        },
    )
    assert r.status_code == 200
    assert r.json()["access_token"] != tokens["access_token"]

    # 旧刷新令牌轮换后不可再用：泄漏的旧令牌不能长期复用。
    again = client.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": c["client_id"],
            "client_secret": c["client_secret"],
        },
    )
    assert again.status_code == 400


def test_revoke_returns_200_even_for_unknown_token(client):
    """RFC 7009：未知令牌也返回 200，避免变成令牌探测接口。"""
    r = client.post("/revoke", data={"token": "never-existed"})
    assert r.status_code == 200


def test_tokens_are_stored_hashed_only(client):
    """库里不能有明文令牌——数据库泄露不应等于凭证泄露。"""
    from app import store

    c = register(client)
    verifier, challenge = pkce_pair()
    code = authorize_and_consent(
        client, client_id=c["client_id"], redirect_uri=c["redirect_uris"][0],
        challenge=challenge,
    )
    tokens = get_token(
        client, client_id=c["client_id"], client_secret=c["client_secret"],
        code=code, verifier=verifier, redirect_uri=c["redirect_uris"][0],
    ).json()

    with store.session() as db:
        rows = db.query(store.TokenRow).all()
        stored = {r.token_hash for r in rows}
    assert tokens["access_token"] not in stored
    assert tokens["refresh_token"] not in stored
    # 但哈希能对上，说明存的是它。
    assert store.sha256_hex(tokens["access_token"]) in stored


def test_healthz_does_not_leak_secrets(client):
    """健康检查接口常暴露在公网上，不能回显任何配置值。"""
    body = client.get("/healthz").json()
    assert body["status"] == "ok"
    text = str(body)
    assert "sk-upstream-test" not in text
    assert "hunter2" not in text
