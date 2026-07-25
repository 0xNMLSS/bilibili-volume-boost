"""Deeper probe: how context menu opens FX; can we reopen silently?"""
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

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        assert box

        # Trusted right-click → inspect menu item keys + listeners
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(500)

        menu_dump = page.evaluate(
            """() => {
              const item = [...document.querySelectorAll('li,[data-action]')].find(
                (e) => (e.textContent || '').trim() === '视频音效调节' || e.getAttribute('data-action') === 'audio'
              );
              if (!item) return { err: 'no item' };
              const keys = Object.keys(item);
              const proto = Object.getOwnPropertyNames(Object.getPrototypeOf(item) || {});
              // vue / react / bilibili custom
              const special = {};
              for (const k of keys) {
                if (/^__|^_|^\$|vue|react|fiber|vnode|instance/i.test(k)) {
                  const v = item[k];
                  special[k] = typeof v === 'object' && v
                    ? Object.keys(v).slice(0, 25)
                    : typeof v;
                }
              }
              // walk parents for special keys
              const parentSpecial = [];
              let p = item;
              for (let i = 0; i < 8 && p; i++) {
                const ks = Object.keys(p).filter((k) => /__|vue|react|fiber|\$/i.test(k));
                if (ks.length) parentSpecial.push({ tag: p.tagName, className: String(p.className).slice(0, 80), ks });
                p = p.parentElement;
              }
              // getEventListeners if available (chrome)
              let listeners = null;
              try {
                if (typeof getEventListeners === 'function') {
                  listeners = getEventListeners(item);
                  listeners = Object.fromEntries(
                    Object.entries(listeners).map(([t, arr]) => [t, arr.length])
                  );
                }
              } catch (e) {}
              return {
                tag: item.tagName,
                className: item.className,
                dataAction: item.getAttribute('data-action'),
                html: item.outerHTML.slice(0, 300),
                keys: keys.slice(0, 40),
                special,
                parentSpecial,
                listeners,
                menuHtml: (item.closest('ul, .bpx-player-contextmenu, [class*=context]') || item.parentElement)?.outerHTML?.slice(0, 800),
              };
            }"""
        )
        print("MENU", json.dumps(menu_dump, ensure_ascii=False, indent=2)[:6000])

        # Click open with trusted click
        page.locator('[data-action="audio"]').first.click(timeout=5000)
        page.wait_for_timeout(800)
        opened = page.evaluate("() => !!document.querySelector('.bl-audio-panel')")
        print("opened", opened)

        # After open: dump panel internals + any store
        panel_info = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return null;
              const keys = Object.keys(panel).filter((k) => /__|vue|react|fiber|\$/i.test(k));
              const special = {};
              for (const k of keys) {
                const v = panel[k];
                special[k] = typeof v === 'object' && v ? Object.keys(v).slice(0, 30) : typeof v;
              }
              // look for close button / hide
              const close = panel.querySelector('[class*=close], [class*=Close], button');
              return {
                className: panel.className,
                special,
                close: close && { tag: close.tagName, className: close.className, text: (close.textContent||'').trim().slice(0,40) },
                gainExists: !!document.querySelector('.bl-audio-panel-left-gain-center'),
              };
            }"""
        )
        print("PANEL", json.dumps(panel_info, ensure_ascii=False, indent=2)[:4000])

        # Hide via CSS class (like script), then try set gain
        page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return;
              panel.style.cssText = 'opacity:0;pointer-events:none;position:fixed;left:-10000px;top:0;z-index:-1';
            }"""
        )
        page.wait_for_timeout(200)
        set_gain = page.evaluate(
            """() => {
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              if (!root) return { ok: false, reason: 'no root' };
              const track = root.querySelector('.bui-track') || root;
              const rect = track.getBoundingClientRect();
              // even if offscreen, rect may be 0 — try reading tip after synthetic
              const tip = root.querySelector('.bui-thumb-tooltip');
              return {
                ok: true,
                rect: { w: rect.width, h: rect.height, l: rect.left, t: rect.top },
                tip: tip && tip.textContent,
              };
            }"""
        )
        print("HIDDEN_GAIN", set_gain)

        # Close panel properly if there's a way, then try reopen via synthetic from a REAL click handler
        # Install interceptor: on next real click anywhere, fire contextmenu+menu click
        page.evaluate(
            """() => {
              window.__bvbReopen = { tried: false, ok: false };
              document.addEventListener('pointerdown', function handler(e) {
                if (window.__bvbReopen.tried) return;
                window.__bvbReopen.tried = true;
                // remove panel first
                document.querySelector('.bl-audio-panel')?.remove();
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width * 0.5;
                const y = r.top + r.height * 0.5;
                const fire = (type, button=2) => area.dispatchEvent(new MouseEvent(type, {
                  bubbles:true, cancelable:true, clientX:x, clientY:y, button, buttons: button===2?2:0, view:window
                }));
                fire('mousedown', 2);
                fire('contextmenu', 2);
                fire('mouseup', 2);
                setTimeout(() => {
                  const item = document.querySelector('[data-action="audio"]');
                  if (item) item.click();
                  setTimeout(() => {
                    window.__bvbReopen.ok = !!document.querySelector('.bl-audio-panel');
                    window.__bvbReopen.menu = !!item;
                  }, 300);
                }, 100);
              }, { capture: true, once: true });
            }"""
        )
        # Trusted click on page (simulates our slider gesture)
        page.mouse.click(box["x"] + 20, box["y"] + 20)
        page.wait_for_timeout(800)
        reopen = page.evaluate("() => window.__bvbReopen")
        print("REOPEN_FROM_GESTURE", reopen)

        # Alternative: keep panel in DOM forever (don't remove) — just hide. Does gain still work with 0-size rect?
        # Re-open with trusted right-click again
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)
        page.locator('[data-action="audio"]').first.click(timeout=5000)
        page.wait_for_timeout(500)
        # Hide but keep layout size with visibility/clip instead of left:-10000
        clip_test = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return { err: 'no panel' };
              panel.style.cssText = 'position:fixed;left:0;top:0;opacity:0.01;pointer-events:none;z-index:-1;transform:none';
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const track = root.querySelector('.bui-track') || root;
              const rect = track.getBoundingClientRect();
              const ratio = (6 + 12) / 24;
              const x = rect.left + rect.width * ratio;
              const y = rect.top + rect.height / 2;
              const opts = { bubbles:true, cancelable:true, composed:true, clientX:x, clientY:y, pointerId:1, pointerType:'mouse', buttons:1, view:window };
              track.dispatchEvent(new PointerEvent('pointerdown', opts));
              track.dispatchEvent(new PointerEvent('pointerup', { ...opts, buttons:0 }));
              track.dispatchEvent(new MouseEvent('click', opts));
              const tip = root.querySelector('.bui-thumb-tooltip');
              return {
                rect: { w: rect.width, h: rect.height, l: rect.left },
                tip: tip && tip.textContent,
              };
            }"""
        )
        print("CLIP_SET_GAIN", clip_test)

        # Search webpack/chunk for audio panel open strings
        strings = page.evaluate(
            """() => {
              const out = [];
              const re = /视频音效调节|audio-panel|AudioPanel|openAudio|showAudio|data-action.?audio/i;
              for (const k of Object.keys(window)) {
                try {
                  const v = window[k];
                  if (typeof v === 'string' && re.test(v)) out.push('window.' + k);
                  if (typeof v === 'function' && re.test(String(v).slice(0, 200))) out.push('fn:' + k);
                } catch (e) {}
              }
              // player internals deeper
              const p = window.player;
              if (p) {
                const seen = new Set();
                const walk = (obj, prefix, depth) => {
                  if (!obj || depth > 3 || seen.has(obj) || out.length > 100) return;
                  seen.add(obj);
                  let keys = [];
                  try { keys = Object.keys(obj); } catch (e) { return; }
                  for (const k of keys) {
                    const path = prefix + k;
                    if (/audio|effect|panel|context|menu|gain|equal/i.test(k)) out.push(path);
                    try {
                      const v = obj[k];
                      if (v && typeof v === 'object') walk(v, path + '.', depth + 1);
                    } catch (e) {}
                  }
                };
                walk(p, 'player.', 0);
              }
              return out.slice(0, 120);
            }"""
        )
        print("STRINGS", json.dumps(strings, ensure_ascii=False, indent=2)[:5000])

        (OUT / "fx-open2.json").write_text(
            json.dumps(
                {
                    "menu_dump": menu_dump,
                    "panel_info": panel_info,
                    "hidden_gain": set_gain,
                    "reopen": reopen,
                    "clip_test": clip_test,
                    "strings": strings,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
