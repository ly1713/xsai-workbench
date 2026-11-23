"""Real Chromium acceptance for platform capabilities, tri-state config, and crawl scheduling."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright


FRONT = os.environ.get("XSAI_FRONT_URL", "http://127.0.0.1:5201")
API = os.environ.get("XSAI_API_URL", "http://127.0.0.1:9201")
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-18-capabilities-scheduling")
PASSWORD = "accept1234"

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        desktop = browser.new_context(viewport={"width": 1440, "height": 900})
        page = desktop.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: api_5xx.append(f"{r.status} {r.url}") if r.url.startswith(FRONT + "/api/") and r.status >= 500 else None)

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill(PASSWORD)
        page.get_by_role("button", name="进入工作台").click()
        page.wait_for_url("**/#/overview", timeout=15000)

        # Platform manifest is consumed by the crawl form, not a parallel constant.
        token = page.evaluate("localStorage.getItem('token')")
        platforms = desktop.request.get(
            API + "/api/platforms", headers={"Authorization": f"Bearer {token}"}
        ).json()
        caps = {p["platform"]: p for p in platforms}
        assert {q["value"] for q in caps["douyin"]["download_qualities"]} == {"best", "1080", "720"}
        assert caps["wechat_mp"]["source_types"] == []

        page.locator(".ui-nav-item", has_text="关键词采集").click()
        page.wait_for_url("**/#/crawl", timeout=15000)
        page.get_by_text("露营").first.wait_for(timeout=10000)
        assert page.get_by_text("强制抓评论").count() >= 1
        page.screenshot(path=str(OUT / "crawl-list-1440.png"), full_page=True)

        # Edit a task: verify explicit comment mode survives the UI round-trip.
        page.locator("article.task", has_text="露营").get_by_role("button", name="编辑").click()
        dialog = page.locator(".el-dialog")
        dialog.get_by_text("强制抓取").click()
        dialog.get_by_role("button", name="保存").click()
        page.get_by_text("已保存").wait_for(timeout=5000)

        headers = {"Authorization": f"Bearer {token}"}
        tasks = desktop.request.get(API + "/api/crawl-tasks", headers=headers).json()
        task = next(t for t in tasks if t["keyword"] == "露营")
        assert task["comment_mode"] == "force", task

        # Verify the scheduler contract directly against the isolated DB, without
        # waiting for the production scan interval.
        scheduler_probe = subprocess.run(
            [os.environ.get("PYTHON", "python3"), str(OUT / "probe_scheduler.py")],
            cwd=os.environ.get("XSAI_PLATFORM_DIR", "/www/wwwroot/xsai-workbench/platform-api"),
            capture_output=True,
            text=True,
            check=True,
        )
        scheduler_result = json.loads(scheduler_probe.stdout)
        assert scheduler_result["jobs"] == 1, scheduler_result
        assert scheduler_result["last_attempt_at"], scheduler_result
        (OUT / "scheduler-result.json").write_text(
            json.dumps(scheduler_result, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # Subscription editor: inherited interval and tri-state processing.
        page.locator(".ui-nav-item", has_text="关注列表").click()
        page.wait_for_url("**/#/followed-creators", timeout=15000)
        page.get_by_text("抖音收藏").first.wait_for(timeout=10000)
        page.get_by_role("button", name="新建跟踪").click()
        dialog = page.locator(".el-dialog")
        dialog.get_by_text("继承全局随机区间").wait_for(timeout=5000)
        # The select's current value is rendered by Element Plus on the input;
        # verify the contract over the API rather than depending on popper DOM.
        subs = desktop.request.get(API + "/api/subscriptions", headers=headers).json()
        inherited = next(s for s in subs if s["title"] == "抖音收藏")
        assert inherited["interval_minutes"] is None
        assert inherited["auto_transcribe"] is None
        assert inherited["auto_analyze"] is None
        dialog.get_by_role("button", name="取消").click()
        page.screenshot(path=str(OUT / "followed-list-1440.png"), full_page=True)

        # Settings page is responsive and no longer exposes write-dead LLM/proxy fields.
        page.locator(".ui-nav-item", has_text="系统设置").click()
        page.wait_for_url("**/#/system", timeout=15000)
        assert page.get_by_text("proxy_url").count() == 0
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path=str(OUT / "settings-390.png"), full_page=True)

        assert not page_errors, page_errors
        assert not console_errors, console_errors
        assert not api_5xx, api_5xx
        print(json.dumps({
            "capabilities": {k: {"source_types": [x["value"] for x in v["source_types"]], "qualities": [x["value"] for x in v["download_qualities"]]} for k, v in caps.items()},
            "task": task,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }, ensure_ascii=False, indent=2))
        browser.close()


if __name__ == "__main__":
    main()
