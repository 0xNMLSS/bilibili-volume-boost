"""Measure native vs boost thumb positions at zero/min."""
from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
body = (ROOT / "bilibili_volume_boost.user.js").read_text(encoding="utf-8").split(
    "// ==/UserScript==", 1
)[1].strip()
URL = os.environ.get("BILI_TEST_URL", "https://www.bilibili.com/video/BV1xx411c7mD/")
OUT = ROOT / "debug"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome",
            headless=os.environ.get("PW_HEADLESS", "1") != "0",
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        ctx = browser.new_context(locale="zh-CN", viewport={"width": 1400, "height": 900})
        ctx.add_init_script(
            "window.__BILI_VOL_BOOST_E2E__=true;"
            "try{localStorage.setItem('bili-vol-boost:debug','1');"
            "localStorage.setItem('bili-vol-boost:gain','1');}catch(e){}"
        )
        ctx.add_init_script(body)
        page = ctx.new_page()
        page.goto(URL, wait_until="domcontentloaded", timeout=90_000)
        page.evaluate(
            "(src)=>{window.__BILI_VOL_BOOST_E2E__=true;if(!window.__biliVolBoost)(0,eval)(src);}",
            body,
        )
        page.wait_for_selector("video", state="attached", timeout=90_000)
        page.wait_for_selector(".bpx-player-ctrl-volume", timeout=60_000)
        page.locator("video").first.click(force=True)
        page.wait_for_timeout(800)

        # Force native volume to 0 via player API if available
        page.evaluate(
            """() => {
              const v = document.querySelector('video');
              if (v) { v.volume = 0; v.muted = false; }
              if (window.player && window.player.setVolume) window.player.setVolume(0);
              if (window.__biliVolBoost) window.__biliVolBoost.setBoost(1);
            }"""
        )
        page.wait_for_timeout(300)

        btn = page.locator(".bpx-player-ctrl-volume").first
        b = btn.bounding_box()
        page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] - 6)
        page.wait_for_timeout(1200)

        # Try drag native track to absolute bottom
        info = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const card = panel?.querySelector('.bvb-card');
              const ourTrack = panel?.querySelector('.bvb-track');
              const ourThumb = panel?.querySelector('.bvb-thumb');
              const ourNum = panel?.querySelector('.bvb-num');

              // find native number + thumb-like circle
              const natives = [...box.querySelectorAll('*')].filter(el => !el.closest('#bili-vol-boost-panel'));
              const nativeNum = natives.find(el => /^\s*\d{1,3}\s*$/.test((el.textContent||'').trim()) && el.childElementCount===0);
              const circles = natives.filter(el => {
                const r = el.getBoundingClientRect();
                return r.width >= 8 && r.width <= 16 && Math.abs(r.width-r.height)<3;
              });
              const nativeThumb = circles.sort((a,b)=>a.getBoundingClientRect().bottom-b.getBoundingClientRect().bottom)[0];
              const tracks = natives.filter(el => {
                const r = el.getBoundingClientRect();
                return r.height > 40 && r.width <= 8;
              });
              const nativeTrack = tracks.sort((a,b)=>b.getBoundingClientRect().height-a.getBoundingClientRect().height)[0];

              const R = el => {
                if (!el) return null;
                const r = el.getBoundingClientRect();
                return { top: +r.top.toFixed(1), bottom: +r.bottom.toFixed(1), h: +r.height.toFixed(1),
                         cy: +((r.top+r.bottom)/2).toFixed(1) };
              };

              return {
                videoVolume: document.querySelector('video')?.volume,
                videoMuted: document.querySelector('video')?.muted,
                nativeNum: nativeNum?.textContent?.trim(),
                ourNum: ourNum?.textContent?.trim(),
                nativeTrack: R(nativeTrack),
                nativeThumb: R(nativeThumb),
                ourTrack: R(ourTrack),
                ourThumb: R(ourThumb),
                card: R(card),
                box: R(box),
                thumbCenterDeltaY: (nativeThumb && ourThumb)
                  ? +(((ourThumb.getBoundingClientRect().top+ourThumb.getBoundingClientRect().bottom)/2)
                    - ((nativeThumb.getBoundingClientRect().top+nativeThumb.getBoundingClientRect().bottom)/2)).toFixed(1)
                  : null,
                thumbBottomDeltaY: (nativeThumb && ourThumb)
                  ? +(ourThumb.getBoundingClientRect().bottom - nativeThumb.getBoundingClientRect().bottom).toFixed(1)
                  : null,
              };
            }"""
        )
        print(json.dumps(info, ensure_ascii=False, indent=2))

        clip = page.evaluate(
            """() => {
              const box = document.querySelector('.bpx-player-ctrl-volume-box');
              const panel = document.getElementById('bili-vol-boost-panel');
              const a = box.getBoundingClientRect();
              const b = panel.querySelector('.bvb-card').getBoundingClientRect();
              const left = Math.min(a.left,b.left)-8, top=Math.min(a.top,b.top)-8;
              const right=Math.max(a.right,b.right)+8, bottom=Math.max(a.bottom,b.bottom)+8;
              return {x:Math.max(0,left),y:Math.max(0,top),width:right-left,height:bottom-top};
            }"""
        )
        page.screenshot(path=str(OUT / "zero-align.png"), clip=clip)
        print("saved", OUT / "zero-align.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
