"""Download npd.2 widget and extract non-CSS audio panel logic."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent
URL = "https://s1.hdslb.com/bfs/static/player/main/widgets/npd.2.4281d996.js"


def main() -> None:
    text = urllib.request.urlopen(URL, timeout=60).read().decode("utf-8", "replace")
    (OUT / "npd2.js").write_text(text, encoding="utf-8")
    print("len", len(text))

    # Strip huge CSS push blobs roughly
    logic = re.sub(r'push\(\[t\.id,"[^"]{200,}"', 'push([t.id,"CSS"', text)

    keys = [
        "bl-audio-panel",
        "音量增强",
        "视频音效",
        "left-gain",
        "AudioEffect",
        "audioEffect",
        "showPanel",
        "openPanel",
        "gainValue",
        "setGain",
        "\"audio\"",
        "'audio'",
    ]
    hits = []
    for k in keys:
        for m in re.finditer(re.escape(k), logic):
            start = max(0, m.start() - 100)
            end = min(len(logic), m.end() + 160)
            snip = logic[start:end].replace("\n", " ")
            if "push([t.id" in snip and "CSS" in snip:
                continue
            hits.append({"k": k, "snip": snip})
            if sum(1 for h in hits if h["k"] == k) >= 8:
                break

    # Also search core.js for context menu audio action
    core = "https://s1.hdslb.com/bfs/static/player/main/core.a846b5dd.js"
    core_text = urllib.request.urlopen(core, timeout=60).read().decode("utf-8", "replace")
    (OUT / "core.js").write_text(core_text, encoding="utf-8")
    print("core len", len(core_text))
    for pat in [
        r".{0,80}视频音效调节.{0,120}",
        r".{0,60}data-action.{0,80}",
        r".{0,40}action\s*===\s*[\"']audio[\"'].{0,100}",
        r".{0,40}case\s*[\"']audio[\"'].{0,100}",
        r".{0,50}[\"']audio[\"']\s*:\s*function.{0,120}",
        r".{0,50}bl-audio.{0,80}",
    ]:
        ms = list(re.finditer(pat, core_text))
        print("core", pat, len(ms))
        for m in ms[:6]:
            hits.append({"k": "core:" + pat[:30], "snip": m.group(0).replace("\n", " ")[:280]})

    # Search all widget urls listed? just grep local for switch audio
    for m in re.finditer(r".{0,30}audio.{0,30}panel.{0,80}", core_text, re.I):
        hits.append({"k": "core-audio-panel", "snip": m.group(0)[:280]})
        if len([h for h in hits if h["k"] == "core-audio-panel"]) > 15:
            break

    (OUT / "npd2-hits.json").write_text(
        json.dumps(hits[:80], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("wrote", len(hits), "hits")
    for h in hits[:40]:
        print(h["k"], "=>", h["snip"][:220])
        print("---")


if __name__ == "__main__":
    main()
