"""Search player bundles / nano for audio panel open API."""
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
        # Capture click handlers from the start
        ctx.add_init_script(
            """() => {
              window.__bvbCap = [];
              const orig = EventTarget.prototype.addEventListener;
              EventTarget.prototype.addEventListener = function(type, listener, options) {
                try {
                  if (typeof listener === 'function' && (type === 'click' || type === 'contextmenu' || type === 'mousedown')) {
                    const src = Function.prototype.toString.call(listener);
                    if (/audio|contextmenu|data-action|bl-audio|音效|action/i.test(src)) {
                      window.__bvbCap.push({
                        type,
                        tag: this && this.tagName,
                        cls: this && String(this.className || '').slice(0, 60),
                        src: src.slice(0, 500),
                      });
                      window.__bvbLast = listener;
                      window.__bvbLastTarget = this;
                    }
                  }
                } catch (e) {}
                return orig.call(this, type, listener, options);
              };
            }"""
        )
        page = ctx.new_page()
        page.goto(
            "https://www.bilibili.com/video/BV1xx411c7mD/",
            wait_until="domcontentloaded",
            timeout=90_000,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(2500)

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)

        result = page.evaluate(
            """() => {
              const out = {
                cap: (window.__bvbCap || []).slice(0, 30),
                hasLast: typeof window.__bvbLast === 'function',
                lastSrc: window.__bvbLast && String(window.__bvbLast).slice(0, 800),
              };

              // Search performance resource scripts text via cache? can't easily.
              // Walk nano / player for strings
              const hits = [];
              const seen = new Set();
              const interesting = (s) => /bl-audio-panel|视频音效调节|data-action|AudioPanel|audioPanel|openAudio|showAudioPanel/i.test(s);
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 4 || hits.length > 50 || seen.has(obj)) return;
                seen.add(obj);
                let keys = [];
                try { keys = Object.getOwnPropertyNames(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (hits.length > 50) return;
                  let v;
                  try { v = obj[k]; } catch (e) { continue; }
                  if (interesting(k)) hits.push('key:' + prefix + k);
                  if (typeof v === 'function') {
                    try {
                      const s = Function.prototype.toString.call(v);
                      if (interesting(s)) {
                        hits.push('fn:' + prefix + k);
                        window.__hitFns = window.__hitFns || [];
                        window.__hitFns.push({ path: prefix + k, src: s.slice(0, 400) });
                      }
                    } catch (e) {}
                  } else if (v && typeof v === 'object') {
                    walk(v, prefix + k + '.', depth + 1);
                  }
                }
              };
              try { walk(window.player, 'player.', 0); } catch (e) {}
              try { walk(window.nano, 'nano.', 0); } catch (e) {}
              try { walk(window.__PLAYER__, '__PLAYER__.', 0); } catch (e) {}

              // Enumerate webpack chunk modules looking for bl-audio
              const chunkNames = Object.keys(window).filter((k) => /webpackChunk/i.test(k));
              out.chunkNames = chunkNames;
              for (const name of chunkNames) {
                const chunk = window[name];
                if (!Array.isArray(chunk)) continue;
                // webpack chunk push array may have cache at chunk.forEach modules
              }

              // Try calling last captured listener with fake event on audio item
              let invoked = null;
              if (typeof window.__bvbLast === 'function') {
                try {
                  const item = document.querySelector('[data-action="audio"]');
                  const ev = new MouseEvent('click', { bubbles:true, cancelable:true, view:window });
                  Object.defineProperty(ev, 'target', { get: () => item });
                  Object.defineProperty(ev, 'currentTarget', { get: () => window.__bvbLastTarget || item });
                  window.__bvbLast.call(window.__bvbLastTarget, ev);
                  invoked = { ok: true, panel: !!document.querySelector('.bl-audio-panel') };
                } catch (e) {
                  invoked = { ok: false, err: String(e) };
                }
              }
              out.invoked = invoked;
              out.hits = hits;
              out.hitFns = (window.__hitFns || []).slice(0, 20);
              return out;
            }"""
        )
        print(json.dumps(result, ensure_ascii=False, indent=2)[:15000])

        # Also: after trusted PW click open, find who owns panel and if there's show/hide API
        page.locator(".bpx-player-contextmenu.bpx-player-active [data-action='audio']").click(timeout=5000)
        page.wait_for_timeout(600)
        after = page.evaluate(
            """() => {
              // Search all script contents in DOM? no.
              // Look for elements with properties referencing panel
              const panel = document.querySelector('.bl-audio-panel');
              let host = panel;
              const chain = [];
              while (host && chain.length < 8) {
                const keys = Object.keys(host).filter((k) => k.length > 2);
                chain.push({ tag: host.tagName, cls: String(host.className).slice(0,50), keys: keys.slice(0, 20) });
                host = host.parentElement;
              }
              // player core often on window.player or container.__player
              const container = document.querySelector('.bpx-player-container') || document.querySelector('#bilibili-player');
              const ckeys = container ? Object.keys(container).slice(0, 40) : [];
              let p = null;
              for (const k of Object.keys(container || {})) {
                if (/player|instance|core/i.test(k)) {
                  try { p = container[k]; } catch (e) {}
                }
              }
              // dig bpx player from element
              const dig = [];
              const el = document.querySelector('.bpx-player-container');
              if (el) {
                for (const k of Object.getOwnPropertyNames(el)) {
                  dig.push(k);
                }
                // also symbols?
              }
              return { chain, ckeys, dig: dig.slice(0, 40), playerType: typeof window.player };
            }"""
        )
        print("AFTER", json.dumps(after, ensure_ascii=False, indent=2)[:5000])

        (OUT / "fx-bundle.json").write_text(
            json.dumps({"result": result, "after": after}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
