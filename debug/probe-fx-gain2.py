from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


def open_fx(page):
    area = page.locator(".bpx-player-video-area").first
    box = area.bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
    page.wait_for_timeout(400)
    page.locator("text=视频音效调节").first.click(timeout=8000)
    page.wait_for_timeout(800)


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
        page.wait_for_timeout(1200)
        open_fx(page)

        # Set gain by clicking absolute position for target dB
        # ratio = (db+12)/24
        def set_db(db: float):
            root = page.locator(".bl-audio-panel-left-gain-center").first
            gb = root.bounding_box()
            ratio = (db + 12) / 24
            page.mouse.click(gb["x"] + gb["width"] * ratio, gb["y"] + gb["height"] / 2)
            page.wait_for_timeout(300)

        set_db(6)
        state = page.evaluate(
            """() => {
              const tip = document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip');
              const bar = document.querySelector('.bl-audio-panel-left-gain-center .bui-bar-normal');
              const dump = {};
              for (const store of [localStorage, sessionStorage]) {
                for (let i = 0; i < store.length; i++) {
                  const k = store.key(i);
                  const v = store.getItem(k) || '';
                  if (/gain|audio|effect|eq|loud|panel|bl-audio|sound/i.test(k+v)) {
                    dump[k] = v.slice(0, 300);
                  }
                }
              }
              // scan window for gain-looking values
              const hints = [];
              const p = window.player;
              if (p) {
                for (const k of Object.getOwnPropertyNames(p)) {
                  try {
                    const val = p[k];
                    if (typeof val === 'number' && Math.abs(val) <= 12 && val !== 0 && /gain|db|vol|audio|effect/i.test(k)) {
                      hints.push(['player.'+k, val]);
                    }
                  } catch (e) {}
                }
              }
              return {
                tip: tip && tip.textContent,
                bar: bar && bar.getAttribute('style'),
                dump,
                hints,
              };
            }"""
        )
        print(json.dumps(state, ensure_ascii=False, indent=2)[:6000])

        # Try to find Vue/React fiber or bui slider callback via __vue__
        deep = page.evaluate(
            """() => {
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const keys = [];
              let el = root;
              for (let i = 0; i < 8 && el; i++) {
                keys.push({
                  class: el.className && String(el.className).slice(0, 60),
                  vue: !!(el.__vue__ || el.__vueParentComponent || el._vnode),
                  react: Object.keys(el).filter(k => k.startsWith('__react')).slice(0,5),
                  own: Object.keys(el).filter(k => !k.startsWith('on')).slice(0,20),
                });
                el = el.parentElement;
              }
              // bui slider might store value on dataset
              return {
                keys,
                dataset: root && {...root.dataset},
                areaDataset: root && root.querySelector('.bui-area') && {...root.querySelector('.bui-area').dataset},
              };
            }"""
        )
        print("DEEP", json.dumps(deep, ensure_ascii=False, indent=2)[:4000])

        # Close panel (X) then see if gain persists audibly / in storage
        page.locator(".bl-audio-panel").locator("text=×").first.click(timeout=2000).catch(lambda e: None)
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        # reopen
        open_fx(page)
        tip2 = page.evaluate(
            "() => document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent"
        )
        print("reopen tip", tip2)
        browser.close()


if __name__ == "__main__":
    main()
