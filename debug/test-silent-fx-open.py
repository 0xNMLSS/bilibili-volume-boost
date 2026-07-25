"""Prime with one trusted right-click, then slider silently opens official FX (no GainNode)."""
from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
# Full file including userscript header — inject body only for eval, but need document-start hook via init
raw = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8")
body = raw.split("// ==/UserScript==", 1)[1].strip()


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
        # document-start hook must run before player
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(800)

        has_handler = page.evaluate(
            "() => !!(window.__biliVolBoost && window.__biliVolBoost.getMenuHandler())"
        )
        print("handler", has_handler)

        # Prime: one trusted right-click (do not open audio manually)
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        primed = page.evaluate("() => window.__biliVolBoost.menuPrimed()")
        print("primed", primed)
        # dismiss menu
        page.mouse.click(box["x"] + 10, box["y"] + 10)
        page.wait_for_timeout(300)

        assert page.evaluate(
            "() => !document.querySelector('.bl-audio-panel-left-gain-center')"
        )

        # Hover + drag our slider
        btn = page.locator(".bpx-player-ctrl-volume").first
        b = btn.bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] - 4)
        page.wait_for_timeout(600)
        page.wait_for_selector("#bili-vol-boost-panel", timeout=10_000)

        track = page.locator("#bili-vol-boost-panel .bvb-track")
        tb = track.bounding_box()
        page.mouse.move(tb["x"] + tb["width"] / 2, tb["y"] + tb["height"] * 0.25)
        page.mouse.down()
        page.mouse.move(tb["x"] + tb["width"] / 2, tb["y"] + 4, steps=6)
        page.mouse.up()
        page.wait_for_timeout(1200)

        has_gain = page.evaluate(
            "() => !!document.querySelector('.bl-audio-panel-left-gain-center')"
        )
        mode = page.evaluate("() => window.__biliVolBoost.getMode()")
        tip = page.evaluate(
            "() => document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent"
        )
        # Ensure no createMediaElementSource / GainNode path exposed
        src = page.evaluate("() => String(window.__biliVolBoost.commitDb)")
        print("after drag", "gain=", has_gain, "mode=", mode, "tip=", tip)

        browser.close()
        if not has_handler or not primed:
            print("FAIL prime/handler")
            return 1
        if not has_gain or mode != "official":
            print("FAIL")
            return 1
        if "createMediaElementSource" in body or "createGain(" in body:
            print("FAIL local Web Audio still in script")
            return 1
        if tip is None:
            print("FAIL no tip")
            return 1
        print("=== SILENT FX OPEN OK ===")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
