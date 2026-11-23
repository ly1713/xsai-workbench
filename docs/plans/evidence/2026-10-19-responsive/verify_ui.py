"""Walk every workbench page at one viewport and prove it does not overflow."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-responsive")
SCREEN = os.environ["XSAI_SCREEN"]
WIDTH, HEIGHT = (int(v) for v in os.environ["XSAI_VIEWPORT"].split("x"))
CHROME = Path(
    os.environ.get(
        "XSAI_CHROME",
        "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
    )
)

PAGES = [
    ("overview", "总览"),
    ("accounts", "账号中心"),
    ("crawl", "关键词采集"),
    ("followed-creators", "关注列表"),
    ("assets", "素材库"),
    ("pipeline", "处理队列"),
    ("models", "模型接入"),
    ("ai", "AI 接入"),
    ("system", "系统设置"),
]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    console_errors: list[str] = []
    page_errors: list[str] = []
    api_5xx: list[str] = []
    pages: list[dict] = []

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
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on(
            "response",
            lambda r: api_5xx.append(f"{r.status} {r.url}")
            if r.status >= 500 and "/api/" in r.url
            else None,
        )

        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)

        for slug, title in PAGES:
            if WIDTH <= 820:
                # Exercise the actual navigation control, not a direct URL jump.
                page.locator(".ui-mobile-nav").get_by_role("link", name=title, exact=True).click(
                    timeout=15000
                )
            else:
                page.locator(".ui-side").get_by_role("link", name=title, exact=True).click(
                    timeout=15000
                )
            page.wait_for_url(f"**/#/{slug}", timeout=15000)
            page.wait_for_function(
                "(title) => document.querySelector('.ui-crumb b')?.textContent?.includes(title)",
                arg=title,
                timeout=15000,
            )
            page.wait_for_timeout(600)

            metrics = page.evaluate(
                """() => {
                  const root = document.documentElement;
                  const main = document.querySelector('main.ui-content');
                  const sidebar = document.querySelector('.ui-side');
                  const mobile = document.querySelector('.ui-mobile-nav');
                  const rect = main ? main.getBoundingClientRect() : null;
                  const sideStyle = sidebar ? getComputedStyle(sidebar) : null;
                  const mobileStyle = mobile ? getComputedStyle(mobile) : null;
                  // Report only page-level overflow. Elements inside a
                  // horizontally scrollable container (tables, mobile nav) are
                  // expected to exceed the viewport and must not be flagged.
                  const scrollableAncestor = (el) => {
                    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
                      const s = getComputedStyle(p);
                      if (s.overflowX === 'auto' || s.overflowX === 'scroll') return true;
                    }
                    return false;
                  };
                  const offenders = [];
                  for (const el of document.querySelectorAll('body *')) {
                    const r = el.getBoundingClientRect();
                    if (r.width === 0) continue;
                    if (r.right > root.clientWidth + 1 && !scrollableAncestor(el)) {
                      offenders.push({
                        tag: el.tagName.toLowerCase(),
                        cls: (el.className || '').toString().slice(0, 60),
                        right: Math.round(r.right),
                        width: Math.round(r.width),
                      });
                    }
                    if (offenders.length >= 5) break;
                  }
                  const clippedButtons = [];
                  for (const el of document.querySelectorAll('button, .ui-btn, .el-button')) {
                    const r = el.getBoundingClientRect();
                    if (r.width === 0) continue;
                    if (r.right > root.clientWidth + 1 && !scrollableAncestor(el)) {
                      clippedButtons.push({ text: (el.textContent || '').trim().slice(0, 30), right: Math.round(r.right) });
                    }
                  }
                  return {
                    scrollWidth: root.scrollWidth,
                    clientWidth: root.clientWidth,
                    innerWidth: window.innerWidth,
                    mainWidth: rect ? Math.round(rect.width) : 0,
                    mainLeft: rect ? Math.round(rect.left) : 0,
                    sidebarDisplay: sideStyle ? sideStyle.display : '',
                    mobileNavDisplay: mobileStyle ? mobileStyle.display : '',
                    offenders,
                    clippedButtons,
                  };
                }"""
            )
            shot = OUT / f"{slug}-{SCREEN}.png"
            page.screenshot(path=str(shot), full_page=False, timeout=15000)
            image = Image.open(shot).convert("RGB")
            stats = ImageStat.Stat(image)
            record = {
                "slug": slug,
                "title": title,
                **metrics,
                "screenshot": str(shot),
                "screenshot_size": list(image.size),
                "screenshot_stddev": [round(v, 2) for v in stats.stddev],
                "screenshot_nonblank": list(image.size) == [WIDTH, HEIGHT]
                and sum(stats.stddev) > 10,
            }
            record["no_horizontal_overflow"] = metrics["scrollWidth"] <= metrics["innerWidth"]
            record["passed"] = (
                record["no_horizontal_overflow"]
                and metrics["mainWidth"] >= min(WIDTH - 28, 300)
                and not metrics["offenders"]
                and not metrics["clippedButtons"]
                and record["screenshot_nonblank"]
            )
            pages.append(record)

        if WIDTH <= 820:
            nav_ok = (
                pages[0]["sidebarDisplay"] == "none"
                and pages[0]["mobileNavDisplay"] in ("flex", "block")
            )
        else:
            nav_ok = pages[0]["sidebarDisplay"] != "none" and pages[0]["mobileNavDisplay"] == "none"

        result = {
            "screen": SCREEN,
            "viewport": [WIDTH, HEIGHT],
            "chrome": str(CHROME),
            "pages": pages,
            "nav_ok": nav_ok,
            "console_errors": console_errors,
            "page_errors": page_errors,
            "api_5xx": api_5xx,
        }
        result["passed"] = (
            nav_ok
            and all(p["passed"] for p in pages)
            and not console_errors
            and not page_errors
            and not api_5xx
        )
        browser.close()

    (OUT / f"result-{SCREEN}.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), "utf8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
