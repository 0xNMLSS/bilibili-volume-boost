"""Try localStore audioEffect.gain and webpack module search for setGain/showEffect."""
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
        page.wait_for_timeout(2500)

        ls = page.evaluate(
            """() => {
              const out = {};
              for (let i = 0; i < localStorage.length; i++) {
                const k = localStorage.key(i);
                const v = localStorage.getItem(k) || '';
                if (/audio|effect|gain|bpx|player|eq/i.test(k + v.slice(0, 200))) {
                  out[k] = v.slice(0, 300);
                }
              }
              return out;
            }"""
        )
        print("LS", json.dumps(ls, ensure_ascii=False, indent=2)[:5000])

        # Open panel once with trusted click, then find object graph from panel DOM upward / weak refs
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click()
        page.wait_for_timeout(800)

        after = page.evaluate(
            """() => {
              // After panel open, search again for setGain / showEffect owners
              const hits = [];
              const seen = new Set();
              const roots = [window.player, window.player && window.player.__core && window.player.__core(), window];
              // also traverse all elements with properties
              document.querySelectorAll('.bl-audio-panel, .bpx-player-container, .bpx-player-video-area').forEach((el) => roots.push(el));

              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 4 || hits.length > 50 || seen.has(obj)) return;
                // skip window almost entirely after first level
                if (obj === window && depth > 0) return;
                seen.add(obj);
                try {
                  if (obj.state && 'showEffect' in obj.state) {
                    hits.push({ kind: 'menuStore', path: prefix, showEffect: obj.state.showEffect });
                    window.__menuStore = obj;
                  }
                  if (typeof obj.setGain === 'function') {
                    const src = Function.prototype.toString.call(obj.setGain);
                    if (/db2gain|audioCtx|setTargetAtTime/.test(src)) {
                      hits.push({ kind: 'setGain', path: prefix, src: src.slice(0, 160) });
                      window.__gainObj = obj;
                    }
                  }
                  if (typeof obj.showPanel === 'function') {
                    hits.push({ kind: 'showPanel', path: prefix });
                    window.__showPanelObj = obj;
                  }
                } catch (e) {}
                let keys = [];
                try {
                  keys = depth === 0 ? Object.getOwnPropertyNames(obj) : Object.keys(obj);
                } catch (e) { return; }
                for (const k of keys.slice(0, 80)) {
                  if (k.length > 40) continue;
                  try {
                    const v = obj[k];
                    if (!v || (typeof v !== 'object' && typeof v !== 'function')) continue;
                    if (/store|plugin|effect|audio|menu|atom|controller|config|nodes|element/i.test(k) || depth < 1) {
                      walk(v, prefix + '.' + k, depth + 1);
                    }
                  } catch (e) {}
                }
              };
              for (const r of roots) {
                try { walk(r, r === window ? 'window' : (r && r.className) || 'root', 0); } catch (e) {}
              }

              // Try showPanel / setGain
              let actions = {};
              if (window.__showPanelObj) {
                try { window.__showPanelObj.hidePanel(); actions.hide = true; } catch (e) { actions.hideErr = String(e); }
              }
              if (window.__gainObj) {
                try { window.__gainObj.setGain(9); actions.gain9 = true; } catch (e) { actions.gainErr = String(e); }
              }
              if (window.__menuStore) {
                try { window.__menuStore.setState({ showEffect: false }); actions.hideStore = true; } catch (e) {}
              }
              return new Promise((r) => setTimeout(() => {
                actions.tip = document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent;
                actions.panelDisplay = document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display;
                actions.hits = hits;
                r(actions);
              }, 500));
            }"""
        )
        print("AFTER", json.dumps(after, ensure_ascii=False, indent=2)[:10000])

        # Re-show via store only
        reopen = page.evaluate(
            """() => {
              if (!window.__menuStore) return { ok: false };
              window.__menuStore.setState({ showEffect: true });
              return new Promise((r) => setTimeout(() => r({
                showEffect: window.__menuStore.state.showEffect,
                display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
                tip: document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent,
              }), 600));
            }"""
        )
        print("REOPEN_STORE", reopen)

        (OUT / "fx-local-gain.json").write_text(
            json.dumps({"ls": ls, "after": after, "reopen": reopen}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
