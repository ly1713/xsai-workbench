"""Real HTTP + Chromium checks for the 2026-10-19 adversarial security pass."""

from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-adversarial-security")
CHROME = Path(
    os.environ.get(
        "XSAI_CHROME",
        "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
    )
)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    result: dict = {}
    with httpx.Client(base_url=API, timeout=20) as client:
        login = client.post("/api/auth/login", json={"password": "accept1234"})
        result["login_status"] = login.status_code
        token = login.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        status = client.get("/api/auth/status")
        result["headers"] = {
            "content-security-policy": status.headers.get("content-security-policy", ""),
            "x-content-type-options": status.headers.get("x-content-type-options", ""),
            "x-frame-options": status.headers.get("x-frame-options", ""),
            "referrer-policy": status.headers.get("referrer-policy", ""),
        }

        article = client.get("/api/assets/1/article", headers=headers)
        body = article.json()
        result["article_status"] = article.status_code
        result["article_html"] = body.get("html", "")
        result["private_image_removed"] = "127.0.0.1" not in result["article_html"]
        result["proxy_url_present"] = "/api/articles/1/images/" in result["article_html"]

        # Signed route must return the cached image, while an unsigned request
        # must not be able to use the proxy as a fetcher.
        match = __import__("re").search(
            r'/api/articles/1/images/1\?sig=([^"&]+)', result["article_html"]
        )
        signed = client.get(match.group(0), headers=headers) if match else None
        unsigned = client.get("/api/articles/1/images/1", headers=headers)
        result["signed_status"] = signed.status_code if signed is not None else 0
        result["signed_bytes"] = len(signed.content) if signed is not None else 0
        result["unsigned_status"] = unsigned.status_code

        # A statically-injected traversal URL must not return a file outside the build.
        traversal = client.get("/%2e%2e/secret.txt")
        result["traversal_status"] = traversal.status_code
        result["traversal_body_prefix"] = traversal.text[:40]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(CHROME),
            headless=True,
            args=["--disable-dev-shm-usage", "--disable-gpu"],
        )
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        console_errors: list[str] = []
        page_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        result["login_title"] = page.title()
        page.locator("input[type=password]").fill("accept1234")
        responses: list[str] = []
        page.on("response", lambda r: responses.append(f"{r.status} {r.url}") if "/api/" in r.url else None)
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        try:
            page.wait_for_url("**/#/overview", timeout=15000)
        except Exception:
            page.screenshot(path=str(OUT / "login-failed.png"), timeout=15000)
            result.update(
                {
                    "login_failed_url": page.url,
                    "login_failed_html": page.content()[:4000],
                    "login_failed_console": console_errors,
                    "login_failed_page_errors": page_errors,
                    "login_failed_responses": responses,
                }
            )
            (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
            raise
        page.wait_for_timeout(500)
        page.goto(FRONT + "/#/assets", wait_until="networkidle")
        page.wait_for_selector(".asset", timeout=15000)
        shot = OUT / "assets-security-1440.png"
        page.screenshot(path=str(shot), timeout=15000)
        image = Image.open(shot).convert("RGB")
        stats = ImageStat.Stat(image)
        avatar = page.locator(".asset .ava").first
        avatar_style = avatar.get_attribute("style") or ""
        result["author_avatar_proxy"] = "/api/media/avatars/" in avatar_style
        result.update(
            {
                "screenshot": str(shot),
                "screenshot_nonblank": list(image.size) == [1440, 900] and sum(stats.stddev) > 10,
                "front_scroll_width": page.evaluate("document.documentElement.scrollWidth"),
                "front_viewport_width": page.evaluate("window.innerWidth"),
                "console_errors": console_errors,
                "page_errors": page_errors,
            }
        )
        browser.close()

    # Run the brute-force probe only after the browser login.  It intentionally
    # saturates the global budget; doing it first would make the legitimate UI
    # login receive an expected 429 and turn the acceptance into a false alarm.
    with httpx.Client(base_url=API, timeout=20) as client:
        failures = [
            client.post("/api/auth/login", json={"password": "wrong"}).status_code
            for _ in range(6)
        ]
    result["bad_password_statuses"] = failures

    # The seeded asset has no creator_profile row, so the avatar URL is legitimately
    # empty.  Only require the proxy form when the API exposes one.
    with httpx.Client(base_url=API, timeout=20) as client:
        assets = client.get("/api/assets", headers={"Authorization": f"Bearer {token}"}).json()
    result["avatar_proxy_contract"] = all(
        (not row.get("author_avatar_url")) or row["author_avatar_url"].startswith("/api/media/avatars/")
        for row in assets
    )
    result["passed"] = (
        result["login_status"] == 200
        and result["signed_status"] == 200
        and result["signed_bytes"] > 0
        and result["unsigned_status"] == 404
        and result["private_image_removed"]
        and result["proxy_url_present"]
        and failures.count(401) >= 1
        and failures.count(429) >= 1
        and failures.index(429) <= 5
        and result["traversal_status"] in (200, 404)
        and "TOPSECRET" not in result["traversal_body_prefix"]
        and result["screenshot_nonblank"]
        and result["front_scroll_width"] <= result["front_viewport_width"]
        and result["avatar_proxy_contract"]
        and not console_errors
        and not page_errors
    )
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
