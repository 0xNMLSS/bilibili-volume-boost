"""Find the real contextmenu action handler (bypass isTrusted)."""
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
        page.wait_for_timeout(2000)

        # Hook addEventListener before opening menu to capture click handlers
        page.evaluate(
            """() => {
              window.__captured = [];
              const orig = EventTarget.prototype.addEventListener;
              EventTarget.prototype.addEventListener = function(type, listener, options) {
                try {
                  if ((type === 'click' || type === 'mousedown' || type === 'pointerup') && typeof listener === 'function') {
                    const el = this;
                    const cls = (el.className && String(el.className)) || el.id || el.tagName;
                    if (/context|menu|bpx|player|audio/i.test(String(cls)) || el === document || el === window) {
                      window.__captured.push({
                        type,
                        cls: String(cls).slice(0, 80),
                        src: String(listener).slice(0, 300),
                      });
                      // stash interesting ones
                      if (/audio|contextmenu|data-action|action/i.test(String(listener))) {
                        window.__audioListener = listener;
                        window.__audioListenerTarget = el;
                      }
                    }
                  }
                } catch (e) {}
                return orig.call(this, type, listener, options);
              };
            }"""
        )

        # Reload player interaction - open trusted menu
        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(500)

        info = page.evaluate(
            """() => {
              const ul = document.querySelector('.bpx-player-contextmenu');
              const item = document.querySelector('[data-action="audio"]');
              // Walk for on* properties and prototype
              const dump = (el, label) => {
                if (!el) return null;
                const keys = Object.keys(el).filter((k) => /hook|react|vue|on|store|fiber/i.test(k));
                const ons = {};
                for (const k of ['onclick','onmousedown','onmouseup']) {
                  if (el[k]) ons[k] = String(el[k]).slice(0, 200);
                }
                return { label, tag: el.tagName, className: String(el.className).slice(0, 80), keys, ons };
              };
              // Search player for function containing 'audio' action string
              const fnHits = [];
              const seen = new Set();
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 3 || fnHits.length > 40 || seen.has(obj)) return;
                seen.add(obj);
                let keys = [];
                try { keys = Object.getOwnPropertyNames(obj); } catch (e) { return; }
                for (const k of keys) {
                  let v;
                  try { v = obj[k]; } catch (e) { continue; }
                  if (typeof v === 'function') {
                    const s = Function.prototype.toString.call(v);
                    if (/data-action|视频音效|audio-panel|bl-audio|action===.audio|action==.audio|\"audio\"/.test(s)) {
                      fnHits.push({ path: prefix + k, snippet: s.slice(0, 240) });
                      window['__fn_' + fnHits.length] = v;
                      window['__fn_path_' + fnHits.length] = prefix + k;
                    }
                  } else if (v && typeof v === 'object') {
                    walk(v, prefix + k + '.', depth + 1);
                  }
                }
              };
              try { walk(window.player, 'player.', 0); } catch (e) {}
              // also search webpack chunk modules if present
              const wpKeys = Object.keys(window).filter((k) => /webpack|__PLAYER|bili|nano/i.test(k)).slice(0, 30);

              return {
                dumps: [dump(item, 'item'), dump(ul, 'ul'), dump(ul && ul.parentElement, 'ulParent')],
                captured: (window.__captured || []).slice(0, 40),
                hasAudioListener: typeof window.__audioListener === 'function',
                audioListenerSrc: window.__audioListener && String(window.__audioListener).slice(0, 400),
                fnHits,
                wpKeys,
              };
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:12000])

        # Try invoking captured fnHits
        invoke = page.evaluate(
            """() => {
              const out = [];
              for (let i = 1; i <= 20; i++) {
                const fn = window['__fn_' + i];
                if (typeof fn !== 'function') break;
                const path = window['__fn_path_' + i];
                try {
                  // try common call shapes
                  const attempts = [
                    () => fn.call(window.player, 'audio'),
                    () => fn.call(window.player, { action: 'audio' }),
                    () => fn('audio'),
                    () => fn({ action: 'audio' }),
                  ];
                  for (const a of attempts) {
                    try {
                      a();
                      out.push({ path, ok: true, panel: !!document.querySelector('.bl-audio-panel') });
                      if (document.querySelector('.bl-audio-panel')) return out;
                    } catch (e) {
                      out.push({ path, err: String(e).slice(0, 120) });
                    }
                  }
                } catch (e) {
                  out.push({ path, err: String(e).slice(0, 120) });
                }
              }
              return out;
            }"""
        )
        print("INVOKE", json.dumps(invoke, ensure_ascii=False, indent=2)[:4000])

        (OUT / "fx-handler.json").write_text(
            json.dumps({"info": info, "invoke": invoke}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
