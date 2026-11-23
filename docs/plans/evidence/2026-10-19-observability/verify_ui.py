"""Real Chromium check for the SSE stream, queue totals and task log timeline."""

from __future__ import annotations

import json
import os
from pathlib import Path

from PIL import Image, ImageStat
from playwright.sync_api import sync_playwright


FRONT = os.environ["XSAI_FRONT_URL"]
API = os.environ["XSAI_API_URL"]
JOB_ID = int(os.environ["XSAI_JOB_ID"])
EVENT_ID = int(os.environ["XSAI_EVENT_ID"])
ALERT_ID = int(os.environ["XSAI_ALERT_ID"])
OUT = Path("/www/wwwroot/xsai-workbench/docs/plans/evidence/2026-10-19-observability")
SCREEN = os.environ.get("XSAI_SCREEN", "desktop")
WIDTH, HEIGHT = (int(v) for v in os.environ.get("XSAI_VIEWPORT", "1440x900").split("x"))
CHROME = Path(os.environ.get(
    "XSAI_CHROME",
    "/home/ztb/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
))


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    console_errors: list[str] = []
    page_errors: list[str] = []
    api_5xx: list[str] = []
    sse_events: list[str] = []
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
        context = browser.new_context(viewport={"width": WIDTH, "height": HEIGHT})
        page = context.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))

        def on_response(resp):
            if resp.status >= 500 and "/api/" in resp.url:
                api_5xx.append(f"{resp.status} {resp.url}")
            if "/api/events/stream" in resp.url:
                result["sse_status"] = resp.status

        page.on("response", on_response)
        page.goto(FRONT + "/#/login", wait_until="networkidle")
        page.locator("input[type=password]").fill("accept1234")
        page.get_by_role("button", name="进入工作台").click(timeout=15000)
        page.wait_for_url("**/#/overview", timeout=15000)

        page.goto(FRONT + "/#/pipeline", wait_until="networkidle")
        page.wait_for_selector(f"text=#{JOB_ID}", timeout=15000)
        page.wait_for_function(
            "() => window.__sseSeen === true",
            timeout=15000,
        ) if False else None

        # Open a real browser EventSource and let it replay the outbox. The
        # fetch API waits for a complete body, which an SSE endpoint by design
        # never sends; EventSource is the actual client contract.
        page.evaluate(
            """(expectedJobId) => new Promise((resolve, reject) => {
                const source = new EventSource('/api/events/stream?last_event_id=0');
                const timer = setTimeout(() => { source.close(); reject(new Error('sse timeout')); }, 8000);
                source.addEventListener('asset_status', (event) => {
                    const payload = JSON.parse(event.data || '{}');
                    if (payload.job_id !== expectedJobId) return;
                    clearTimeout(timer);
                    window.__xsaiSse = { id: event.lastEventId, data: event.data };
                    source.close();
                    resolve();
                });
                source.onerror = () => {
                    clearTimeout(timer);
                    source.close();
                    reject(new Error('sse error'));
                };
            })""",
            JOB_ID,
        )
        result["sse_event"] = page.evaluate("window.__xsaiSse")
        sse_events.append(json.dumps(result["sse_event"], ensure_ascii=False))

        page.get_by_role("button", name="日志").first.click(timeout=15000)
        page.wait_for_selector(".pq-log-list", timeout=15000)
        logs = page.locator(".pq-log-msg").all_inner_texts()
        result["logs"] = logs
        result["timeline_visible"] = len(logs) >= 2 and any("503" in text for text in logs)
        result["log_error_tone"] = page.locator(".pq-log.error").count() >= 1
        result["alert_visible"] = page.get_by_text("上游 503，连续重试后失败").count() > 0
        ack = page.locator(".pq-alert").get_by_role("button", name="确认")
        result["alert_acknowledge_visible"] = ack.count() > 0
        if ack.count():
            ack.first.click(timeout=15000)
            page.wait_for_timeout(300)
            result["alert_acknowledged"] = page.get_by_role("button", name="确认").count() == 0
        else:
            result["alert_acknowledged"] = False
        result["total_text"] = page.locator(".pq-stat").first.inner_text()
        result["summary_text"] = page.locator(".pq-summary").inner_text()
        result["scroll_width"] = page.evaluate("document.documentElement.scrollWidth")
        result["viewport_width"] = page.evaluate("window.innerWidth")
        result["page_height"] = page.evaluate("document.documentElement.scrollHeight")
        shot = OUT / f"pipeline-{SCREEN}.png"
        page.screenshot(path=str(shot), full_page=False, timeout=15000)
        image = Image.open(shot).convert("RGB")
        stats = ImageStat.Stat(image)
        result["screenshot"] = str(shot)
        result["screenshot_size"] = list(image.size)
        result["screenshot_stddev"] = [round(v, 2) for v in stats.stddev]
        result["screenshot_nonblank"] = list(image.size) == [WIDTH, HEIGHT] and sum(stats.stddev) > 10
        result["console_errors"] = console_errors
        result["page_errors"] = page_errors
        result["api_5xx"] = api_5xx
        result["sse_excerpt"] = "\n".join(sse_events)
        result["sse_replayed"] = (
            result["sse_event"] is not None
            and '"asset_id": 4242' in result["sse_event"].get("data", "")
            and f'"job_id": {JOB_ID}' in result["sse_event"].get("data", "")
            and result.get("sse_status") in (None, 200)
        )
        result["passed"] = (
            result["timeline_visible"]
            and result["alert_visible"]
            and result["alert_acknowledge_visible"]
            and result["alert_acknowledged"]
            and result["log_error_tone"]
            and result["screenshot_nonblank"]
            and result["scroll_width"] <= result["viewport_width"]
            and not console_errors
            and not page_errors
            and not api_5xx
            and result["sse_replayed"]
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
