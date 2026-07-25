"""Headed Chrome live check for current userscript file."""
from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
USERSCRIPT = ROOT / "bilibili_volume_boost.user.js"
OUT = ROOT / "debug"
URL = os.environ.get("BILI_TEST_URL", "https://www.bilibili.com/video/BV1xx411c7mD/")


def main() -> int:
    src = USERSCRIPT.read_text(encoding="utf-8")
    body = src.split("// ==/UserScript==", 1)[1].strip()
    ver = next(l for l in src.splitlines() if "@version" in l)
    print(ver)
    print("file has bvb-label class:", "bvb-label" in src)
    print("file creates 增强 label node:", "label.textContent = '增强'" in src)

    OUT.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel=os.environ.get("PW_CHANNEL", "chrome"),
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--autoplay-policy=no-user-gesture-required",
            ],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(
            "window.__BILI_VOL_BOOST_E2E__=true;"
            "try{localStorage.setItem('bili-vol-boost:debug','1');"
            "localStorage.setItem('bili-vol-boost:gain','1');}catch(e){}"
        )
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.on(
            "console",
            lambda m: print(f"[console:{m.type}] {m.text}")
            if "Bili Vol Boost" in m.text
            else None,
        )

        print("goto", URL)
        page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
        page.evaluate(
            """(src) => {
              window.__BILI_VOL_BOOST_E2E__ = true;
              if (!window.__biliVolBoost) (0, eval)(src);
            }""",
            body,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(1000)

        btn = page.locator(".bpx-player-ctrl-volume").first
        box = btn.bounding_box()
        assert box
        print("hover speaker icon at", box)
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] - 6)
        page.wait_for_timeout(1500)

        info = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const card = panel && panel.querySelector('.bvb-card');
              const label = panel && panel.querySelector('.bvb-label');
              const br = (el) => {
                if (!el) return null;
                const r = el.getBoundingClientRect();
                return {
                  w: Math.round(r.width),
                  h: Math.round(r.height),
                  top: Math.round(r.top),
                  bottom: Math.round(r.bottom),
                };
              };
              const boxR = box && box.getBoundingClientRect();
              const cardR = card && card.getBoundingClientRect();
              return {
                hasLabel: !!label,
                labelText: label && label.textContent,
                box: br(box),
                card: br(card),
                heightDelta:
                  boxR && cardR
                    ? Math.abs(Math.round(cardR.height) - Math.round(boxR.height))
                    : null,
                topDelta:
                  boxR && cardR
                    ? Math.abs(Math.round(cardR.top) - Math.round(boxR.top))
                    : null,
                panelHtml: panel ? panel.outerHTML.slice(0, 400) : null,
              };
            }"""
        )
        print("LIVE:", json.dumps(info, ensure_ascii=False, indent=2))

        clip = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const a = box.getBoundingClientRect();
              const b = (panel.querySelector('.bvb-card') || panel).getBoundingClientRect();
              const left = Math.min(a.left, b.left) - 10;
              const top = Math.min(a.top, b.top) - 10;
              const right = Math.max(a.right, b.right) + 10;
              const bottom = Math.max(a.bottom, b.bottom) + 10;
              return {
                x: Math.max(0, left),
                y: Math.max(0, top),
                width: right - left,
                height: bottom - top,
              };
            }"""
        )
        pair = OUT / "chrome-live-pair.png"
        page.screenshot(path=str(pair), clip=clip)
        page.screenshot(path=str(OUT / "chrome-live-full.png"), full_page=False)
        print("saved", pair)

        page.wait_for_timeout(4000)
        browser.close()

    failed = []
    if info.get("hasLabel"):
        failed.append("still has 增强 label")
    if info.get("heightDelta") not in (0, 1, 2):
        failed.append(f"heightDelta={info.get('heightDelta')}")
    if info.get("card") is None:
        failed.append("panel missing on speaker hover")
    if failed:
        print("FAIL:", failed)
        return 1
    print("=== CHROME LIVE OK ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
