"""
Chrome smoke test for bilibili_volume_boost.user.js
Usage:
  py -3 debug/volume-boost-e2e.py
  set PW_HEADLESS=0 && py -3 debug/volume-boost-e2e.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
USERSCRIPT = ROOT / "bilibili_volume_boost.user.js"
TEST_URL = os.environ.get(
    "BILI_TEST_URL",
    # Normal UGC sample (not the copyright-shell BV used by av-shell-playfix)
    "https://www.bilibili.com/video/BV1xx411c7mD/",
)
HEADLESS = os.environ.get("PW_HEADLESS", "1") != "0"
CHANNEL = os.environ.get("PW_CHANNEL", "chrome")


def extract_userscript_body(source: str) -> str:
    marker = "// ==/UserScript=="
    end = source.find(marker)
    if end < 0:
        raise SystemExit("Invalid userscript header")
    return source[end + len(marker) :].strip()


def main() -> int:
    body = extract_userscript_body(USERSCRIPT.read_text(encoding="utf-8"))
    logs: list[dict[str, str]] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=CHANNEL,
            headless=HEADLESS,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--autoplay-policy=no-user-gesture-required",
            ],
        )
        context = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        context.add_init_script(
            """
            window.__BILI_VOL_BOOST_E2E__ = true;
            try { localStorage.setItem('bili-vol-boost:debug', '1'); } catch (e) {}
            """
        )
        context.add_init_script(body)

        page = context.new_page()

        def on_console(msg):
            text = msg.text
            logs.append({"type": msg.type, "text": text})
            if "Bili Vol Boost" in text or msg.type == "error":
                print(f"[console:{msg.type}] {text}")

        page.on("console", on_console)

        print("Navigating to", TEST_URL)
        page.goto(TEST_URL, wait_until="domcontentloaded", timeout=90_000)

        # Fallback inject if init script was wiped by early navigation / SPA
        page.evaluate(
            """(src) => {
              window.__BILI_VOL_BOOST_E2E__ = true;
              try { localStorage.setItem('bili-vol-boost:debug', '1'); } catch (e) {}
              if (!window.__biliVolBoost) {
                (0, eval)(src);
              }
            }""",
            body,
        )

        page.wait_for_selector("video", state="attached", timeout=90_000)
        # B站 often keeps video opacity:0 until interaction
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.wait_for_timeout(2000)

        # Click player once so AudioContext can resume
        page.locator("video").first.click(force=True, timeout=10_000)
        page.wait_for_timeout(500)

        backend = page.evaluate(
            """
            async () => {
              const deadline = Date.now() + 15000;
              while (Date.now() < deadline) {
                const b = window.__biliVolBoost;
                if (b && typeof b.setBoost === 'function') {
                  b.setBoost(2);
                  const video = document.querySelector('video');
                  const g = b.graphs && video ? b.graphs.get(video) : null;
                  return {
                    ok: true,
                    gain: b.loadGain(),
                    gainNode: g ? g.gain.gain.value : null,
                    videoVolume: video ? video.volume : null,
                  };
                }
                await new Promise((r) => setTimeout(r, 200));
              }
              return { ok: false, reason: '__biliVolBoost not exposed' };
            }
            """
        )
        print("backend", backend)
        assert backend.get("ok"), backend.get("reason", "backend missing")
        assert abs(float(backend["gain"]) - 2) < 1e-6, backend
        if backend.get("gainNode") is not None:
            assert abs(float(backend["gainNode"]) - 2) < 1e-6, backend

        stored = page.evaluate("() => localStorage.getItem('bili-vol-boost:gain')")
        assert stored in ("2", "2.0"), f"storage={stored!r}"

        # Open native volume popover and expect official-style boost panel
        vol = page.locator(".bpx-player-ctrl-volume").first
        vol.hover(timeout=15_000)
        page.wait_for_timeout(1000)

        panel = page.locator("#bili-vol-boost-panel")
        panel.wait_for(state="visible", timeout=10_000)
        num = panel.locator(".bvb-num").inner_text().strip()
        print("boost panel number:", num)
        assert num.isdigit() and int(num) >= 100, num

        # Drag thumb toward top → expect near 200
        track = panel.locator(".bvb-track")
        box = track.bounding_box()
        assert box, "track not visible"
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] * 0.1)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 2, steps=8)
        page.mouse.up()
        page.wait_for_timeout(300)
        num_after = panel.locator(".bvb-num").inner_text().strip()
        print("boost after drag:", num_after)
        assert int(num_after) >= 350, num_after

        playfix_logs = [l for l in logs if "Bili Vol Boost" in l["text"]]
        assert any("loaded" in l["text"] for l in playfix_logs), playfix_logs
        assert any(
            "own-graph" in l["text"] or "panel mounted" in l["text"] or "official-style" in l["text"]
            for l in playfix_logs
        ), playfix_logs

        shot = ROOT / "debug" / "volume-boost-e2e.png"
        shot.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(shot), full_page=False)
        print("Screenshot:", shot)

        print("\n=== E2E PASS ===")
        browser.close()
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print("\n=== E2E FAIL ===", e, file=sys.stderr)
        raise
