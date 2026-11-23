"""Real Chromium acceptance for storage lifecycle (isolated instance).

Run from platform-api after starting the temporary API/UI:
  uv run python ../docs/plans/evidence/2026-10-18-storage-lifecycle/verify_storage_ui.py
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


BASE = "http://127.0.0.1:5182"
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-storage-lifecycle")
TMP = Path(os.environ.get("XSAI_STORAGE_ACCEPT_DIR", "/tmp/xsai-storage-accept-1sff4f"))
PASSWORD = "storage-accept-123"
ASSET_ID = 1

console_errors: list[str] = []
page_errors: list[str] = []
bad_responses: list[str] = []


def wait_for(predicate, seconds: float = 20.0, interval: float = 0.25):
    deadline = time.time() + seconds
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    raise AssertionError("condition timed out")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        def on_response(resp):
            if resp.url.startswith(BASE + "/api/") and resp.status >= 500:
                bad_responses.append(f"{resp.status} {resp.url}")

        page.on("response", on_response)
        page.goto(BASE + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill(PASSWORD)
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)

        page.locator(".ui-nav-item", has_text="素材库").click()
        page.wait_for_url("**/#/assets", timeout=15000)
        if (
            os.environ.get("XSAI_ALLOW_RESEED") == "1"
            and page.locator("article.asset", has_text="存储生命周期验收素材").count() == 0
        ):
            # Re-running against an already-used acceptance DB: restore the seeded
            # asset so this script remains repeatable; normal runs enter with it live.
            subprocess.run(
                [
                    os.environ.get("PYTHON", "python3"),
                    str(OUT / "reseed.py"),
                ],
                check=True,
                cwd=os.environ.get("XSAI_PLATFORM_DIR", "/www/wwwroot/xsai-workbench/platform-api"),
            )
            page.reload(wait_until="networkidle")
        page.get_by_text("存储生命周期验收素材").first.wait_for(timeout=15000)
        page.screenshot(path=str(OUT / "assets-list-1440.png"), full_page=True)

        page.locator("article.asset", has_text="存储生命周期验收素材").get_by_role(
            "button", name="详情"
        ).click()
        drawer = page.locator(".el-drawer")
        drawer.get_by_text("相对目录").wait_for(timeout=5000)
        shown_dir = drawer.locator(".dt-dir").inner_text()
        assert shown_dir == "douyin/acceptance/creator/2026-10-18/ui-asset", shown_dir
        assert str(TMP) not in drawer.inner_text(), "absolute temporary path leaked into detail drawer"
        page.screenshot(path=str(OUT / "asset-detail-relative-1440.png"), full_page=True)
        drawer.get_by_role("button", name="删除").click()
        page.get_by_role("button", name="删除", exact=True).last.click()
        page.get_by_text("已提交删除任务").wait_for(timeout=5000)
        wait_for(lambda: page.locator("article.asset", has_text="存储生命周期验收素材").count() == 0)
        page.screenshot(path=str(OUT / "asset-hidden-after-delete-1440.png"), full_page=True)

        # Detail and media endpoints must be 404 immediately after soft delete.
        token = page.evaluate("localStorage.getItem('token')")
        headers = {"Authorization": f"Bearer {token}"}
        detail = ctx.request.get(f"http://127.0.0.1:9212/api/assets/{ASSET_ID}", headers=headers)
        assert detail.status == 404, detail.text()
        model_calls = ctx.request.get(
            f"http://127.0.0.1:9212/api/assets/{ASSET_ID}/model-calls", headers=headers
        )
        assert model_calls.status == 404, model_calls.text()

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator(".ui-mobile-link", has_text="系统设置").click()
        page.wait_for_url("**/#/system", timeout=15000)
        page.locator(".ui-tabs button.ui-tab", has_text="存储目录").click()
        guard_row = page.locator("tr", has_text="被引用验收根")
        guard_row.get_by_role("button", name="删除").click()
        page.get_by_role("button", name="确认删除").click()
        page.get_by_text("存储根仍被引用").first.wait_for(timeout=5000)
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path=str(OUT / "referenced-root-409-390.png"), full_page=True)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.get_by_role("button", name="取消").click()
        page.screenshot(path=str(OUT / "storage-roots-1440.png"), full_page=True)

        print(
            json.dumps(
                {
                    "relative_dir": shown_dir,
                    "absolute_path_leaked": False,
                    "console_errors": console_errors,
                    "page_errors": page_errors,
                    "api_5xx": bad_responses,
                    "root_guard_checked": True,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        browser.close()


if __name__ == "__main__":
    main()
