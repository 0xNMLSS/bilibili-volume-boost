"""Find closed-over player root with menuStore via getter sources / components."""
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

        info = page.evaluate(
            """() => {
              const p = window.player;
              const descs = Object.getOwnPropertyDescriptors(p);
              const getterSrc = {};
              for (const [k, d] of Object.entries(descs)) {
                if (d.get) {
                  try {
                    const s = Function.prototype.toString.call(d.get);
                    if (/Store|menu|effect|audio|plugin/i.test(s)) getterSrc[k] = s.slice(0, 300);
                  } catch (e) {}
                }
              }
              // Also scan function methods source
              const methodHits = [];
              for (const k of Object.keys(p)) {
                try {
                  const v = p[k];
                  if (typeof v !== 'function') continue;
                  const s = Function.prototype.toString.call(v);
                  if (/showEffect|menuStore|audioEffect|setGain|showPanel/i.test(s)) {
                    methodHits.push({ k, s: s.slice(0, 400) });
                  }
                } catch (e) {}
              }

              const kernel = p.__core();
              const kKeys = Object.keys(kernel || {});
              let components = null;
              try {
                const c = kernel.components;
                components = {
                  type: typeof c,
                  keys: c && typeof c === 'object' ? Object.keys(c).slice(0, 80) : null,
                  isArray: Array.isArray(c),
                  len: Array.isArray(c) ? c.length : null,
                };
                if (c && typeof c === 'object') {
                  window.__comps = c;
                  const names = [];
                  for (const [ck, cv] of Object.entries(c)) {
                    names.push(ck + ':' + (cv && cv.constructor && cv.constructor.name));
                    if (/audio|effect|menu|color/i.test(ck) || (cv && /audio|effect/i.test(String(cv)))) {
                      window.__audioComp = cv;
                    }
                  }
                  components.names = names.slice(0, 80);
                }
              } catch (e) {
                components = { err: String(e) };
              }

              // Walk kernel.player
              const hits = [];
              const seen = new Set();
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 5 || hits.length > 40 || seen.has(obj)) return;
                seen.add(obj);
                try {
                  if (obj.state && typeof obj.state === 'object' && 'showEffect' in obj.state) {
                    hits.push({ kind: 'menuStore', path: prefix });
                    window.__menuStore = obj;
                  }
                  if (typeof obj.setGain === 'function' && (obj.db2gain || obj.audioCtx || obj.gain)) {
                    hits.push({ kind: 'gain', path: prefix });
                    window.__gainObj = obj;
                  }
                  if (typeof obj.show === 'function' && obj.menuStore) {
                    hits.push({ kind: 'plugin', path: prefix });
                    window.__effectPlugin = obj;
                  }
                } catch (e) {}
                let keys = [];
                try { keys = Object.keys(obj); } catch (e) { return; }
                for (const k of keys) {
                  try {
                    const v = obj[k];
                    if (v && typeof v === 'object') walk(v, prefix + '.' + k, depth + 1);
                  } catch (e) {}
                }
              };
              walk(kernel, 'kernel', 0);
              if (kernel.player) walk(kernel.player, 'kernel.player', 0);

              return { getterSrc, methodHits, kKeys, components, hits };
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:12000])

        # Try open
        opened = page.evaluate(
            """() => {
              const out = {};
              if (window.__menuStore) {
                window.__menuStore.setState({ showEffect: true });
                out.viaStore = true;
              }
              if (window.__effectPlugin && typeof window.__effectPlugin.show === 'function') {
                try {
                  window.__effectPlugin.show(document.querySelector('video'));
                  out.viaPlugin = true;
                } catch (e) { out.pluginErr = String(e); }
              }
              if (window.__gainObj) {
                try {
                  window.__gainObj.setGain(6);
                  out.viaGain = true;
                } catch (e) { out.gainErr = String(e); }
              }
              return new Promise((r) => setTimeout(() => {
                out.panel = !!document.querySelector('.bl-audio-panel');
                out.display = document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display;
                out.tip = document.querySelector('.bl-audio-panel-left-gain-center .bui-thumb-tooltip')?.textContent;
                out.showEffect = window.__menuStore && window.__menuStore.state.showEffect;
                r(out);
              }, 1000));
            }"""
        )
        print("OPEN", opened)

        (OUT / "fx-closure.json").write_text(
            json.dumps({"info": info, "opened": opened}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
