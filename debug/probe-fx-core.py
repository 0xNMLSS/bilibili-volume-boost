"""Dig player.__core for menuStore / audioEffect / setGain."""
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
              const core = window.player && window.player.__core;
              if (!core) return { err: 'no __core' };
              const out = {
                type: typeof core,
                keys: Object.keys(core).slice(0, 100),
                proto: [],
              };
              try {
                out.proto = Object.getOwnPropertyNames(Object.getPrototypeOf(core) || {})
                  .filter((k) => {
                    try { return typeof core[k] === 'function'; } catch (e) { return false; }
                  })
                  .slice(0, 80);
              } catch (e) {}
              const found = {};
              const objs = [];
              const seen = new Set();
              const walk = (obj, prefix, depth) => {
                if (!obj || depth > 4 || objs.length > 40 || seen.has(obj)) return;
                seen.add(obj);
                try {
                  if (obj.state && typeof obj.state === 'object' && 'showEffect' in obj.state) {
                    objs.push({ kind: 'menuStore', path: prefix, showEffect: obj.state.showEffect });
                    window.__menuStore = obj;
                  }
                  if (typeof obj.get === 'function') {
                    const g = obj.get();
                    if (g && typeof g === 'object' && 'audioEffect' in g) {
                      objs.push({ kind: 'localStore', path: prefix, audioEffect: g.audioEffect });
                      window.__localStore = obj;
                    }
                  }
                  if (typeof obj.setGain === 'function') {
                    objs.push({ kind: 'setGain', path: prefix });
                    window.__setGainObjs = window.__setGainObjs || [];
                    window.__setGainObjs.push(obj);
                  }
                  if (obj.audioEffect && typeof obj.audioEffect === 'object') {
                    objs.push({
                      kind: 'audioEffectField',
                      path: prefix,
                      keys: Object.keys(obj.audioEffect).slice(0, 30),
                      hasShowPanel: typeof obj.audioEffect.showPanel === 'function',
                      hasSetGain: typeof obj.audioEffect.setGain === 'function',
                    });
                    window.__audioPlugin = obj;
                  }
                  if (typeof obj.show === 'function' && typeof obj.hide === 'function' && obj.menuStore) {
                    objs.push({ kind: 'effectPlugin', path: prefix });
                    window.__effectPlugin = obj;
                  }
                } catch (e) {}
                let keys = [];
                try { keys = Object.keys(obj); } catch (e) { return; }
                for (const k of keys) {
                  if (/store|plugin|effect|audio|menu|atom|widget|component/i.test(k) || depth < 2) {
                    try {
                      const v = obj[k];
                      if (v && typeof v === 'object') walk(v, prefix + '.' + k, depth + 1);
                    } catch (e) {}
                  }
                }
              };
              walk(core, 'core', 0);
              out.objs = objs;
              out.found = found;
              return out;
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2)[:12000])

        # Try open via menuStore
        opened = page.evaluate(
            """() => {
              const ms = window.__menuStore;
              if (!ms) return { ok: false, reason: 'no menuStore' };
              ms.setState({ showEffect: true });
              return new Promise((r) => setTimeout(() => {
                const panel = document.querySelector('.bl-audio-panel');
                r({
                  showEffect: ms.state.showEffect,
                  panel: !!panel,
                  gain: !!document.querySelector('.bl-audio-panel-left-gain-center'),
                  display: panel && getComputedStyle(panel).display,
                });
              }, 1000));
            }"""
        )
        print("OPEN", opened)

        # Try plugin.show(video)
        shown = page.evaluate(
            """() => {
              const plugin = window.__effectPlugin || window.__audioPlugin;
              const video = document.querySelector('video');
              if (!plugin) return { ok: false, reason: 'no plugin' };
              const out = { keys: Object.keys(plugin).slice(0, 40) };
              try {
                if (typeof plugin.show === 'function') {
                  plugin.show(video);
                  out.called = 'show';
                } else if (plugin.audioEffect && typeof plugin.audioEffect.showPanel === 'function') {
                  plugin.audioEffect.showPanel();
                  out.called = 'showPanel';
                }
              } catch (e) {
                out.err = String(e);
              }
              return new Promise((r) => setTimeout(() => {
                out.panel = !!document.querySelector('.bl-audio-panel');
                out.gain = !!document.querySelector('.bl-audio-panel-left-gain-center');
                out.display = document.querySelector('.bl-audio-panel') && getComputedStyle(document.querySelector('.bl-audio-panel')).display;
                r(out);
              }, 800));
            }"""
        )
        print("SHOW", shown)

        # setGain direct
        gain = page.evaluate(
            """() => {
              const list = window.__setGainObjs || [];
              const results = [];
              for (const obj of list.slice(0, 5)) {
                try {
                  obj.setGain(6);
                  results.push({ ok: true });
                } catch (e) {
                  results.push({ err: String(e) });
                }
              }
              // also via localStore?
              if (window.__localStore) {
                try {
                  const cur = window.__localStore.get() || {};
                  window.__localStore.set({ audioEffect: { ...(cur.audioEffect || {}), gain: 6 } });
                  results.push({ localSet: true, val: window.__localStore.get().audioEffect });
                } catch (e) {
                  results.push({ localErr: String(e) });
                }
              }
              return results;
            }"""
        )
        print("GAIN", gain)

        (OUT / "fx-core.json").write_text(
            json.dumps(
                {"info": info, "opened": opened, "shown": shown, "gain": gain},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
