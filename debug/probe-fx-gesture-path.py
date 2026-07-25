"""Mimic userscript gesture: pointerdown on volume ctrl, then silent open."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"
ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8").split(
    "// ==/UserScript==", 1
)[1].strip()


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(1500)

        # A: open from document pointerup (known good)
        page.evaluate(
            """() => {
              window.__a = {};
              document.addEventListener('pointerup', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true,
                  clientX: r.left + r.width/2, clientY: r.top + r.height/2,
                  button:2, buttons:2, view:window
                }));
                window.__a.item = !!document.querySelector('[data-action="audio"]');
                document.querySelector('[data-action="audio"]')?.click();
                setTimeout(() => {
                  window.__a.panel = !!document.querySelector('.bl-audio-panel');
                  window.__a.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
                }, 400);
              }, { once:true, capture:true });
            }"""
        )
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + 40, box["y"] + 40)
        page.wait_for_timeout(700)
        print("A_doc_pointerup", page.evaluate("() => window.__a"))

        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(400)

        # B: open from volume button pointerdown (like our script)
        page.evaluate(
            """() => {
              window.__b = {};
              const btn = document.querySelector('.bpx-player-ctrl-volume');
              btn.addEventListener('pointerdown', () => {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                area.dispatchEvent(new MouseEvent('contextmenu', {
                  bubbles:true, cancelable:true,
                  clientX: r.left + r.width/2, clientY: r.top + r.height/2,
                  button:2, buttons:2, view:window
                }));
                window.__b.item = !!document.querySelector('[data-action="audio"]');
                document.querySelector('[data-action="audio"]')?.click();
                setTimeout(() => {
                  window.__b.panel = !!document.querySelector('.bl-audio-panel');
                  window.__b.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
                  window.__b.display = document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display;
                }, 500);
              }, { once:true, capture:true });
            }"""
        )
        btn = page.locator(".bpx-player-ctrl-volume").first
        bb = btn.bounding_box()
        page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        page.mouse.down()
        page.wait_for_timeout(700)
        page.mouse.up()
        print("B_volume_pointerdown", page.evaluate("() => window.__b"))

        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(300)

        # C: inject real script and call openOfficialFxPanel from pointerup on volume
        page.evaluate(
            "(s)=>{window.__BILI_VOL_BOOST_E2E__=true;localStorage.setItem('bili-vol-boost:debug','1');(0,eval)(s);}",
            body,
        )
        page.wait_for_timeout(300)
        page.evaluate(
            """() => {
              window.__c = {};
              const btn = document.querySelector('.bpx-player-ctrl-volume');
              btn.addEventListener('pointerup', async () => {
                const ok = await window.__biliVolBoost.openOfficialFxPanel();
                window.__c.ok = ok;
                window.__c.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
                window.__c.mode = window.__biliVolBoost.getMode();
              }, { once:true, capture:true });
            }"""
        )
        page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(1500)
        print("C_script_open", page.evaluate("() => window.__c"))

        (OUT / "fx-gesture-path.json").write_text(
            json.dumps(
                {
                    "a": page.evaluate("() => window.__a"),
                    "b": page.evaluate("() => window.__b"),
                    "c": page.evaluate("() => window.__c"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
