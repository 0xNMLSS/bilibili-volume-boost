"""Locate showPanel / setGain call sites and registration in npd.2 + related widgets."""
from __future__ import annotations

import re
from pathlib import Path

OUT = Path(__file__).resolve().parent
text = (OUT / "npd2.js").read_text(encoding="utf-8")
core = (OUT / "core.js").read_text(encoding="utf-8")


def around(hay: str, needle: str, n: int = 8, rad: int = 250) -> None:
    print("\n====", needle, "====")
    idx = 0
    found = 0
    while found < n:
        i = hay.find(needle, idx)
        if i < 0:
            break
        snip = hay[max(0, i - rad) : i + rad].replace("\n", " ")
        print(f"\n[{found}] ...{snip}...\n")
        found += 1
        idx = i + len(needle)


def main() -> None:
    for needle in [
        "showPanel",
        "hidePanel",
        "showEffect",
        "audioEffect.showPanel",
        "menuStore",
        "effectSelector",
        "setGain",
        "initEffect",
        "AudioEffect",
        "npd.2",
    ]:
        around(text, needle, n=5, rad=220)

    print("\n\n#### CORE ####\n")
    for needle in [
        "showEffect",
        "视频音效",
        "audioEffect",
        "showPanel",
        'action:"audio"',
        "action:'audio'",
        '"audio"',
    ]:
        # only print if few hits
        c = core.count(needle)
        print(needle, "count", c)
        if 0 < c < 30:
            around(core, needle, n=4, rad=180)


if __name__ == "__main__":
    main()
