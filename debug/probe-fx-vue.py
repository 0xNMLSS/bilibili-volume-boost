"""Probe Vue / player for opening audio FX; test hide styles that keep track size."""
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

        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(400)

        vue_info = page.evaluate(
            """() => {
              const item = document.querySelector('[data-action="audio"]');
              const wrap = document.querySelector('.player-wrap');
              const vue = wrap && wrap.__vue__;
              const out = {
                hasVue: !!vue,
                vueKeys: vue ? Object.keys(vue).slice(0, 60) : [],
                methods: [],
                dataKeys: [],
                parentKeys: [],
              };
              if (!vue) return out;
              try {
                out.dataKeys = Object.keys(vue.$data || {}).slice(0, 40);
                out.methods = Object.keys(vue.$options?.methods || {}).slice(0, 80);
                out.parentKeys = vue.$parent ? Object.keys(vue.$parent).slice(0, 40) : [];
                // search method names
                const all = [];
                const walk = (obj, prefix, depth) => {
                  if (!obj || depth > 2 || all.length > 80) return;
                  let keys = [];
                  try { keys = Object.keys(obj); } catch (e) { return; }
                  for (const k of keys) {
                    if (/audio|effect|context|menu|panel|gain|sound/i.test(k)) all.push(prefix + k);
                    try {
                      const v = obj[k];
                      if (v && typeof v === 'object' && !Array.isArray(v)) walk(v, prefix + k + '.', depth + 1);
                    } catch (e) {}
                  }
                };
                walk(vue, 'vue.', 0);
                walk(vue.$options?.methods || {}, 'methods.', 0);
                out.hits = all;
              } catch (e) {
                out.err = String(e);
              }

              // How does menu handle click? Look at ul listeners via vue
              const ul = item && item.closest('ul');
              const ulVue = ul && (ul.__vue__ || ul.parentElement?.__vue__);
              out.ulVue = !!ulVue;
              if (ulVue) {
                out.ulMethods = Object.keys(ulVue.$options?.methods || {}).slice(0, 40);
                out.ulHits = Object.keys(ulVue).filter((k) => /audio|action|menu|click|context/i.test(k));
              }

              // Try clicking via MouseEvent with detail
              return out;
            }"""
        )
        print("VUE", json.dumps(vue_info, ensure_ascii=False, indent=2)[:6000])

        # Trusted open
        page.locator('[data-action="audio"]').first.click()
        page.wait_for_timeout(600)

        # Find vue near panel
        panel_vue = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              if (!panel) return null;
              let el = panel;
              const chain = [];
              for (let i = 0; i < 10 && el; i++) {
                if (el.__vue__) {
                  const v = el.__vue__;
                  chain.push({
                    tag: el.tagName,
                    className: String(el.className).slice(0, 60),
                    methods: Object.keys(v.$options?.methods || {}).slice(0, 50),
                    data: Object.keys(v.$data || {}).slice(0, 40),
                    hits: Object.keys(v).filter((k) => /audio|gain|panel|effect|close|show|visible/i.test(k)).slice(0, 30),
                  });
                }
                el = el.parentElement;
              }
              // Also scan all elements with __vue__ for gain-related
              const hits = [];
              document.querySelectorAll('*').forEach((node) => {
                const v = node.__vue__;
                if (!v) return;
                const methods = Object.keys(v.$options?.methods || {});
                const m = methods.filter((x) => /audio|gain|effect|panel|equal/i.test(x));
                const data = Object.keys(v.$data || {}).filter((x) => /audio|gain|effect|panel/i.test(x));
                if (m.length || data.length || /audio|gain|effect/i.test(node.className || '')) {
                  hits.push({
                    className: String(node.className).slice(0, 80),
                    methods: m,
                    data,
                  });
                }
              });
              return { chain, hits: hits.slice(0, 40) };
            }"""
        )
        print("PANEL_VUE", json.dumps(panel_vue, ensure_ascii=False, indent=2)[:8000])

        # Test: hide with opacity only (keep geometry), set gain to +6
        hide_and_set = page.evaluate(
            """() => {
              const panel = document.querySelector('.bl-audio-panel');
              panel.style.cssText = 'opacity:0 !important; pointer-events:none !important;';
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const track = root.querySelector('.bui-track') || root;
              const rect = track.getBoundingClientRect();
              const ratio = (6 + 12) / 24;
              const x = rect.left + rect.width * ratio;
              const y = rect.top + rect.height / 2;
              const fire = (type, buttons) => {
                const opts = { bubbles:true, cancelable:true, composed:true, clientX:x, clientY:y, pointerId:1, pointerType:'mouse', buttons, view:window };
                track.dispatchEvent(new PointerEvent(type, opts));
                const map = { pointerdown:'mousedown', pointerup:'mouseup', pointermove:'mousemove' };
                if (map[type]) track.dispatchEvent(new MouseEvent(map[type], opts));
              };
              fire('pointerdown', 1);
              fire('pointermove', 1);
              fire('pointerup', 0);
              const tip = root.querySelector('.bui-thumb-tooltip');
              return { rect: { w: rect.width, h: rect.height }, tip: tip && tip.textContent };
            }"""
        )
        print("OPACITY_HIDE_SET", hide_and_set)

        # Test reopen: close panel via close btn, then synthetic contextmenu+click WITHOUT removing user activation tricks
        page.evaluate("() => document.querySelector('.bl-audio-panel-close')?.click()")
        page.wait_for_timeout(400)
        closed = page.evaluate("() => !!document.querySelector('.bl-audio-panel')")
        print("after close", closed)

        # From trusted click: try HTMLElement.click on data-action after synthetic menu
        page.evaluate(
            """() => {
              window.__re = {};
              document.addEventListener('pointerup', function once() {
                const area = document.querySelector('.bpx-player-video-area');
                const r = area.getBoundingClientRect();
                const x = r.left + r.width * 0.5, y = r.top + r.height * 0.5;
                area.dispatchEvent(new MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:x, clientY:y, button:2, buttons:2, view:window }));
                setTimeout(() => {
                  const item = document.querySelector('[data-action="audio"]');
                  window.__re.menu = !!item;
                  if (!item) return;
                  // try multiple click styles
                  item.dispatchEvent(new MouseEvent('mousedown', { bubbles:true, cancelable:true, view:window, button:0 }));
                  item.dispatchEvent(new MouseEvent('mouseup', { bubbles:true, cancelable:true, view:window, button:0 }));
                  item.dispatchEvent(new MouseEvent('click', { bubbles:true, cancelable:true, view:window, button:0 }));
                  item.click();
                  setTimeout(() => {
                    window.__re.panel = !!document.querySelector('.bl-audio-panel');
                    // also try finding vue method on context menu host
                    const ul = document.querySelector('.bpx-player-contextmenu');
                    let host = ul;
                    while (host && !host.__vue__) host = host.parentElement;
                    window.__re.hostVue = !!(host && host.__vue__);
                    if (host && host.__vue__) {
                      const v = host.__vue__;
                      window.__re.hostMethods = Object.keys(v.$options?.methods || {});
                      window.__re.hostData = Object.keys(v.$data || {});
                      // try calling common patterns
                      for (const name of Object.keys(v.$options?.methods || {})) {
                        if (/action|menu|audio|context|click/i.test(name)) {
                          try { v[name]('audio'); window.__re.called = name; } catch (e) {
                            try { v[name]({ action: 'audio' }); window.__re.called = name + ':obj'; } catch (e2) {}
                          }
                        }
                      }
                      setTimeout(() => { window.__re.panelAfterVue = !!document.querySelector('.bl-audio-panel'); }, 200);
                    }
                  }, 200);
                }, 100);
              }, { once: true, capture: true });
            }"""
        )
        page.mouse.click(box["x"] + 30, box["y"] + 30)
        page.wait_for_timeout(1000)
        print("REOPEN2", page.evaluate("() => window.__re"))

        (OUT / "fx-vue-probe.json").write_text(
            json.dumps(
                {
                    "vue_info": vue_info,
                    "panel_vue": panel_vue,
                    "hide_and_set": hide_and_set,
                    "reopen": page.evaluate("() => window.__re"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
