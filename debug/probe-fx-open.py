"""Find how to open FX panel or set gain without context menu."""
from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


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

        # Dump anything audio-effect related on window / player before opening
        before = page.evaluate(
            """() => {
              const hits = [];
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 2) return;
                let keys = [];
                try { keys = Object.getOwnPropertyNames(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (!/audio|effect|gain|equal|loud|sound|eq|panel/i.test(k)) continue;
                  let t = typeof obj[k];
                  let preview = '';
                  try {
                    if (t === 'function') preview = 'fn';
                    else if (t === 'object' && obj[k]) preview = Object.keys(obj[k]).slice(0, 12).join(',');
                    else preview = String(obj[k]).slice(0, 80);
                  } catch (e) { preview = 'err'; }
                  hits.push(prefix + k + ':' + t + ':' + preview);
                  if (hits.length > 80) return;
                }
              };
              walk(window.player, 'player.', 1);
              walk(window.__PLAYERS__, '__PLAYERS__.', 1);
              walk(window, 'window.', 1);
              return hits;
            }"""
        )
        print("BEFORE", json.dumps(before, ensure_ascii=False, indent=2)[:4000])

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        # Inspect menu item for onclick / listeners hint
        menu = page.evaluate(
            """() => {
              const item = [...document.querySelectorAll('*')].find(
                (e) => e.childElementCount === 0 && (e.textContent || '').trim() === '视频音效调节'
              );
              if (!item) return null;
              const parent = item.closest('[class*=context], [class*=menu], li, div');
              return {
                itemClass: item.className,
                parentClass: parent && parent.className,
                parentHtml: parent && parent.outerHTML.slice(0, 500),
                itemHtml: item.outerHTML.slice(0, 300),
              };
            }"""
        )
        print("MENU", json.dumps(menu, ensure_ascii=False, indent=2))

        page.locator("text=视频音效调节").first.click()
        page.wait_for_timeout(800)

        after = page.evaluate(
            """() => {
              const hits = [];
              const walk = (obj, prefix) => {
                if (!obj) return;
                let keys = [];
                try { keys = Object.getOwnPropertyNames(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (!/audio|effect|gain|equal|loud|sound|eq|panel|Bass|Treble/i.test(k)) continue;
                  let preview = '';
                  try {
                    const v = obj[k];
                    preview = typeof v === 'function' ? 'fn' : String(v).slice(0, 100);
                  } catch (e) {}
                  hits.push(prefix + k + '=' + preview);
                }
              };
              walk(window.player, 'player.');
              // indexedDB / local keys with gain after open
              const ls = {};
              for (let i = 0; i < localStorage.length; i++) {
                const k = localStorage.key(i);
                const v = localStorage.getItem(k) || '';
                if (/gain|effect|audioPanel|equalizer|loudness|bl-audio|soundEffect/i.test(k + v)) {
                  ls[k] = v.slice(0, 200);
                }
              }
              return { hits: hits.slice(0, 60), ls };
            }"""
        )
        (OUT / "fx-open-hooks.json").write_text(
            json.dumps({"before": before, "menu": menu, "after": after}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print("AFTER hits", json.dumps(after["hits"], ensure_ascii=False, indent=2)[:3000])
        print("LS keys", list(after["ls"].keys())[:30])
        browser.close()


if __name__ == "__main__":
    main()
