"""Download player scripts and find how audio panel is opened."""
from __future__ import annotations

import json
import re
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
        page.wait_for_timeout(3000)

        urls = page.evaluate(
            """() => performance.getEntriesByType('resource')
              .map((e) => e.name)
              .filter((u) => /player|bpx|audio|html5/i.test(u) && /\\.js(\\?|$)/i.test(u))
              .slice(0, 80)"""
        )
        print("URLS", len(urls))
        for u in urls[:40]:
            print(" ", u[:120])

        hits = []
        for u in urls:
            try:
                resp = page.request.get(u, timeout=30_000)
                if not resp.ok:
                    continue
                text = resp.text()
            except Exception as e:
                continue
            if "bl-audio-panel" in text or "视频音效调节" in text or 'data-action="audio"' in text or "data-action=audio" in text:
                # extract snippets
                for pat in [
                    r".{0,80}bl-audio-panel.{0,120}",
                    r".{0,80}视频音效调节.{0,120}",
                    r".{0,100}action.{0,20}audio.{0,100}",
                    r".{0,80}AudioPanel.{0,120}",
                ]:
                    for m in re.finditer(pat, text):
                        hits.append({"url": u.split("?")[0][-80:], "snip": m.group(0)})
                        if len(hits) > 40:
                            break
                    if len(hits) > 40:
                        break
            if len(hits) > 40:
                break

        print("HITS", json.dumps(hits, ensure_ascii=False, indent=2)[:12000])
        (OUT / "fx-src-hits.json").write_text(
            json.dumps({"urls": urls, "hits": hits}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        browser.close()


if __name__ == "__main__":
    main()
