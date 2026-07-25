"""Understand player.__core and find menuStore elsewhere."""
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
              const core = p.__core;
              const out = {
                coreType: typeof core,
                coreLen: typeof core === 'function' ? core.length : null,
                coreSrc: typeof core === 'function' ? Function.prototype.toString.call(core).slice(0, 500) : null,
              };
              try {
                const r = core();
                out.callResultType = typeof r;
                out.callKeys = r && typeof r === 'object' ? Object.keys(r).slice(0, 50) : null;
                window.__coreRet = r;
              } catch (e) {
                out.callErr = String(e);
              }
              try {
                const r2 = core(p);
                out.callPType = typeof r2;
                out.callPKeys = r2 && typeof r2 === 'object' ? Object.keys(r2).slice(0, 50) : null;
                if (r2) window.__coreRet = r2;
              } catch (e) {
                out.callPErr = String(e);
              }

              const descs = Object.getOwnPropertyDescriptors(p);
              out.interesting = {};
              for (const [k, d] of Object.entries(descs)) {
                if (/core|store|plugin|internal|instance|kernel/i.test(k)) {
                  out.interesting[k] = {
                    type: typeof d.value,
                    get: !!d.get,
                    enumerable: d.enumerable,
                  };
                }
              }
              try { out.elements = p.getElements && Object.keys(p.getElements() || {}).slice(0, 40); } catch (e) {}
              try { out.states = p.getStates && p.getStates(); } catch (e) {}

              const wrap = document.querySelector('.player-wrap');
              const vue = wrap && wrap.__vue__;
              if (vue) {
                const hits = [];
                const seen = new Set();
                const walk = (obj, prefix, depth) => {
                  if (!obj || depth > 5 || hits.length > 20 || seen.has(obj)) return;
                  seen.add(obj);
                  try {
                    if (obj.state && 'showEffect' in obj.state) {
                      hits.push(prefix);
                      window.__menuStore = obj;
                    }
                  } catch (e) {}
                  let keys = [];
                  try { keys = Object.keys(obj); } catch (e) { return; }
                  for (const k of keys) {
                    if (/store|player|core|plugin|menu|audio|effect/i.test(k) || depth < 2) {
                      try {
                        const v = obj[k];
                        if (v && (typeof v === 'object' || typeof v === 'function'))
                          walk(v, prefix + '.' + k, depth + 1);
                      } catch (e) {}
                    }
                  }
                };
                walk(vue, 'vue', 0);
                if (vue.player) walk(vue.player, 'vue.player', 0);
                out.vueHits = hits;
              }
              return out;
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:10000])

        opened = page.evaluate(
            """() => {
              if (!window.__menuStore) return { ok: false };
              window.__menuStore.setState({ showEffect: true });
              return new Promise((r) => setTimeout(() => r({
                showEffect: window.__menuStore.state.showEffect,
                panel: !!document.querySelector('.bl-audio-panel'),
                display: document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display,
              }), 1000));
            }"""
        )
        print("OPEN", opened)

        (OUT / "fx-core2.json").write_text(
            json.dumps({"info": info, "opened": opened}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
