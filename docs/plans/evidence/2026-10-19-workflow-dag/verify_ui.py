"""Real Chromium acceptance for the visible processing DAG."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
ASSET_ID = int(os.environ.get("XSAI_ASSET_ID", "1"))
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-workflow-dag")
SCREEN = os.environ.get("XSAI_SCREEN", "desktop")
WIDTH, HEIGHT = (int(v) for v in os.environ.get("XSAI_VIEWPORT", "1440x900").split("x"))
# Playwright 1.60 defaults to the bundled Chromium 1223 in this workspace.  That
# binary does not advance animation frames on this host, so Vue transitions and
# screenshots never complete.  Chromium 1248 renders normally; keep the choice
# explicit so acceptance cannot silently fall back to the broken build.
CHROME = Path(os.environ.get(
    "XSAI_CHROME",
    "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
))

console_errors: list[str] = []
page_errors: list[str] = []
api_5xx: list[str] = []


def main() -> None:
    if not CHROME.is_file():
        raise RuntimeError(f"Acceptance Chromium not found: {CHROME}")
    OUT.mkdir(parents=True, exist_ok=True)
    result: dict = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=str(CHROME),
            headless=True,
            args=[
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",
                "--disable-backgrounding-occluded-windows",
            ],
        )
        context = browser.new_context(
            viewport={"width": WIDTH, "height": HEIGHT},
        )
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        def on_response(resp):
            if (
                resp.url.startswith(FRONT + "/api/")
                or resp.url.startswith(API + "/api/")
            ) and resp.status >= 500:
                api_5xx.append(f"{resp.status} {resp.url}")

        page.on("response", on_response)
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        login = page.get_by_role("button", name="进入工作台")
        login.wait_for(state="visible", timeout=15000)
        page.wait_for_timeout(250)
        login.click(force=True)
        page.wait_for_url("**/#/overview", timeout=15000)

        page.goto(FRONT + "/#/assets", wait_until="networkidle")
        page.wait_for_selector("text=工作流依赖验收", timeout=15000)
        page.wait_for_function(
            "() => Array.from(document.images).every((img) => img.complete)",
            timeout=15000,
        )
        page.wait_for_timeout(500)
        detail = page.get_by_role("button", name="详情", exact=True).first
        detail.wait_for(state="visible", timeout=15000)
        detail.click(timeout=15000)
        page.wait_for_selector(".el-drawer.open", state="attached", timeout=15000)
        page.wait_for_function(
            """() => {
                const drawer = document.querySelector('.el-drawer.open');
                const overlay = drawer?.closest('.el-overlay');
                if (!drawer || !overlay) return false;
                return !overlay.className.includes('enter-from')
                    && getComputedStyle(overlay).display !== 'none'
                    && drawer.getBoundingClientRect().right <= window.innerWidth + 0.5;
            }""",
            timeout=15000,
        )
        page.wait_for_selector(".wf-steps", timeout=15000)
        steps = page.locator(".wf-step")
        result["step_count"] = steps.count()
        result["step_texts"] = [steps.nth(i).inner_text() for i in range(steps.count())]
        result["waiting_visible"] = any("等待前置" in text for text in result["step_texts"])
        result["blocked_reason_visible"] = any("等待 语音转文字" in text or "等待 视频理解" in text for text in result["step_texts"])
        result["transcribe_queued"] = any("语音转文字" in text and "排队中" in text for text in result["step_texts"])

        page.get_by_role("tab", name=re.compile("爆款拆解")).click(timeout=15000)
        result["breakdown_waiting_visible"] = page.get_by_text("等待前置步骤").count() > 0
        result["breakdown_no_fake_running"] = page.get_by_text("拆解中…").count() == 0
        result["scroll_width"] = page.evaluate("document.documentElement.scrollWidth")
        result["viewport_width"] = page.evaluate("window.innerWidth")
        # Stop polling before capture so the screenshot is a deterministic frame
        # rather than racing a Vue re-render.
        client = context.new_cdp_session(page)
        snapshot = client.send("Page.captureSnapshot", {"format": "mhtml"})["data"]
        (OUT / f"workflow-{SCREEN}.mhtml").write_text(snapshot, "utf8")
        screenshot = OUT / f"workflow-{SCREEN}.png"
        page.screenshot(path=str(screenshot), full_page=False, timeout=15000)
        image = Image.open(screenshot).convert("RGB")
        stats = ImageStat.Stat(image)
        colors = image.getcolors(maxcolors=WIDTH * HEIGHT)
        result["screenshot"] = str(screenshot)
        result["screenshot_size"] = list(image.size)
        result["screenshot_stddev"] = [round(value, 2) for value in stats.stddev]
        result["screenshot_distinct_colors"] = len(colors or [])
        result["screenshot_nonblank"] = (
            list(image.size) == [WIDTH, HEIGHT]
            and sum(stats.stddev) > 10
            and result["screenshot_distinct_colors"] > 20
        )
        result["dom_content_excerpt"] = page.locator(".dt-pin").inner_text()[:600]
        result["body_background"] = page.evaluate(
            "() => getComputedStyle(document.body).backgroundColor"
        )
        result["workflow_box"] = page.locator(".dt-pin").bounding_box()
        result["drawer_debug"] = page.evaluate(
            """() => {
                const el = document.querySelector('.el-drawer');
                const ov = document.querySelector('.el-overlay');
                if (!el) return null;
                const s = getComputedStyle(el);
                const o = ov ? getComputedStyle(ov) : null;
                return {
                    cls: el.className,
                    inline: el.getAttribute('style'),
                    transform: s.transform,
                    display: s.display,
                    visibility: s.visibility,
                    overlayDisplay: o && o.display,
                    overlayVisibility: o && o.visibility,
                    overlayInline: ov ? ov.getAttribute('style') : null,
                    overlayClass: ov ? ov.className : null,
                    transitionComplete: ov ? !ov.className.includes('enter-from') : false,
                    ancestors: (() => {
                        const out = [];
                        let p = el.parentElement;
                        while (p && out.length < 5) {
                            const ps = getComputedStyle(p);
                            out.push({tag: p.tagName, cls: p.className, display: ps.display, transform: ps.transform, inline: p.getAttribute('style')});
                            p = p.parentElement;
                        }
                        return out;
                    })(),
                };
            }"""
        )
        box = result["workflow_box"] or {}
        result["workflow_inside_viewport"] = bool(
            box
            and box["x"] >= 0
            and box["y"] >= 0
            and box["x"] + box["width"] <= result["viewport_width"]
            and box["y"] + box["height"] <= HEIGHT
        )
        browser.close()

    result["console_errors"] = console_errors
    result["page_errors"] = page_errors
    result["api_5xx"] = api_5xx
    result["passed"] = (
        result["step_count"] >= 3
        and result["waiting_visible"]
        and result["blocked_reason_visible"]
        and result["transcribe_queued"]
        and result["breakdown_waiting_visible"]
        and result["breakdown_no_fake_running"]
        and bool(result["workflow_box"] and result["workflow_box"].get("width", 0) > 0)
        and result["workflow_inside_viewport"]
        and result["drawer_debug"]["transitionComplete"]
        and result["screenshot_nonblank"]
        and result["scroll_width"] <= result["viewport_width"]
        and not console_errors
        and not page_errors
        and not api_5xx
    )
    result_path = OUT / f"result-{SCREEN}.json"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
