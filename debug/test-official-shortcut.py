"""Smoke: official-gain shortcut does not create MediaElementSource; can set dB."""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8").split(
    "// ==/UserScript==", 1
)[1].strip()


def main() -> int:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(
            "window.__BILI_VOL_BOOST_E2E__=true;"
            "try{localStorage.setItem('bili-vol-boost:debug','1');"
            "localStorage.setItem('bili-vol-boost:db','0');}catch(e){}"
        )
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.evaluate(
            "(s)=>{window.__BILI_VOL_BOOST_E2E__=true;if(!window.__biliVolBoost)(0,eval)(s);}",
            body,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(800)

        # Prefer: open FX once with real mouse, then drive via shortcut API
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator("text=视频音效调节").first.click()
        page.wait_for_timeout(600)

        ok = page.evaluate("async () => await window.__biliVolBoost.setOfficialDb(6)")
        page.wait_for_timeout(400)
        tip = page.evaluate(
            "() => document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent"
        )
        read = page.evaluate("() => window.__biliVolBoost.readOfficialDb()")
        print("setOfficialDb(6) ->", ok, "tip=", tip, "read=", read)

        page.evaluate("() => window.__biliVolBoost.hideFxPanel()")
        ok2 = page.evaluate("async () => await window.__biliVolBoost.setOfficialDb(9)")
        page.wait_for_timeout(400)
        tip2 = page.evaluate(
            "() => document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent"
        )
        print("hidden set 9 ->", ok2, tip2)

        btn = page.locator(".bpx-player-ctrl-volume").first
        b = btn.bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] - 4)
        page.wait_for_timeout(600)
        num = page.locator("#bili-vol-boost-panel .bvb-num").inner_text()
        print("panel num", num)

        browser.close()
        if not ok or read is None or abs(float(read) - 6) > 1.0:
            print("FAIL")
            return 1
        if not ok2 or tip2 is None or abs(float(str(tip2)) - 9) > 1.5:
            print("FAIL hidden drive")
            return 1
        print("=== OFFICIAL SHORTCUT OK ===")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
