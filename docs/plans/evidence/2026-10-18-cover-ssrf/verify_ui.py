"""Verify the real asset page rejects a private cover URL without a server request."""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-cover-ssrf")


def main() -> None:
    console_errors: list[str] = []
    page_errors: list[str] = []
    api_5xx: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: api_5xx.append(f"{r.status} {r.url}") if r.url.startswith(FRONT + "/api/") and r.status >= 500 else None)
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)
        page.locator(".ui-nav-item", has_text="素材库").click()
        page.wait_for_url("**/#/assets", timeout=15000)
        page.get_by_text("私有封面验收").first.wait_for(timeout=10000)
        page.screenshot(path=str(OUT / "assets-private-cover-1440.png"), full_page=True)

        token = page.evaluate("localStorage.getItem('token')")
        # Resolve the asset id from the isolated API and call the same endpoint
        # the browser uses, with the real session token.
        response = context.request.get(API + "/api/assets?limit=20", headers={"Authorization": f"Bearer {token}"})
        assert response.status == 200, response.text
        payload = response.json()
        assets = payload if isinstance(payload, list) else (payload.get("items") or [])
        asset = next(a for a in assets if a.get("title") == "私有封面验收")
        cover = context.request.get(
            API + f"/api/assets/{asset['asset_id']}/cover", headers={"Authorization": f"Bearer {token}"}
        )
        assert cover.status == 422, cover.text
        assert "不允许访问" in cover.text()

        assert not page_errors, page_errors
        assert not console_errors, console_errors
        assert not api_5xx, api_5xx
        result = {
            "cover_status": cover.status,
            "cover_detail": cover.json().get("detail"),
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }
        (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
