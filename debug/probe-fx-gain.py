from __future__ import annotations

import json
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "debug"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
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

        area = page.locator(".bpx-player-video-area").first
        box = area.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2, button="right")
        page.wait_for_timeout(500)
        page.locator("text=视频音效调节").first.click(timeout=8000)
        page.wait_for_timeout(1200)

        info = page.evaluate(
            """() => {
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              if (!root) return { err: 'no gain slider' };
              const kids = [...root.querySelectorAll('*')].map((e) => ({
                tag: e.tagName,
                class: String(e.className).slice(0, 100),
                style: (e.getAttribute('style') || '').slice(0, 160),
                text: (e.childElementCount === 0 ? (e.textContent || '').trim() : '').slice(0, 30),
              }));
              const panel = document.querySelector('.bl-audio-panel-left');
              let profile = {};
              try { profile = JSON.parse(localStorage.getItem('bpx_player_profile') || '{}'); } catch (e) {}
              return {
                kids,
                panelText: panel ? panel.innerText.slice(0, 600) : null,
                media: profile.media || null,
                gainHtml: root.outerHTML.slice(0, 2500),
              };
            }"""
        )
        (OUT / "fx-gain-probe.json").write_text(
            json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("wrote fx-gain-probe.json")

        gain = page.locator(".bl-audio-panel-left-gain-center").first
        gb = gain.bounding_box()
        assert gb
        # drag toward +12dB (right end)
        page.mouse.click(gb["x"] + gb["width"] * 0.9, gb["y"] + gb["height"] / 2)
        page.wait_for_timeout(600)

        after = page.evaluate(
            """() => {
              const root = document.querySelector('.bl-audio-panel-left-gain-center');
              const pick = (sel) => root && root.querySelector(sel);
              const handle =
                pick('.bui-thumb') ||
                pick('[class*=thumb]') ||
                pick('[class*=Thumb]') ||
                pick('[class*=handle]');
              const track =
                pick('.bui-track') ||
                pick('[class*=track]') ||
                pick('[class*=Track]') ||
                pick('[class*=bar]');
              let profile = {};
              try { profile = JSON.parse(localStorage.getItem('bpx_player_profile') || '{}'); } catch (e) {}
              const texts = [...document.querySelectorAll('.bl-audio-panel-left *')]
                .filter((e) => e.childElementCount === 0)
                .map((e) => (e.textContent || '').trim())
                .filter(Boolean);
              return {
                handleClass: handle && handle.className,
                handleStyle: handle && handle.getAttribute('style'),
                trackClass: track && track.className,
                trackStyle: track && track.getAttribute('style'),
                media: profile.media || null,
                leafTexts: texts.slice(0, 40),
                rootHtml: root ? root.outerHTML.slice(0, 2000) : null,
              };
            }"""
        )
        (OUT / "fx-gain-after.json").write_text(
            json.dumps(after, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(json.dumps(after, ensure_ascii=False, indent=2)[:4000])
        page.screenshot(path=str(OUT / "fx-panel.png"), full_page=False)
        browser.close()


if __name__ == "__main__":
    main()
