#!/usr/bin/env python3
"""Patch talent tooltips for server-side hotfixes the wago.tools client DB2 lacks.

wago.tools exports the client build (hotfixes=false and hotfixes=true are the
same for these tables), so a server hotfix such as Blizzard's Nov 25, 2026
Balance Druid rework is missing from the resolved tooltip text. Zephras' talent
export has the hotfix cache applied, and js/talents.js already carries that
text (CC BY 4.0). For the talents listed below, this script replaces the
tooltip rank text with the js/talents.js text (and drops ranks above the new
max rank). Numbers are never invented: the text is copied as published.

Run after build_talent_tooltips.py:

    python3 tools/talent-tooltips/apply_hotfix_text.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TT = ROOT / "js/talent-tooltips-data.js"
TALENTS = ROOT / "js/talents.js"

# talent id -> (hotfix date, Blizzard notes URL)
NOTES = "https://news.blizzard.com/en-us/article/24315281/wow-forever-hotfixes-november-25-2026"
OVERRIDES = {
    104923: ("2026-11-25", NOTES),  # Improved Wrath -> Starlight Wrath
    104931: ("2026-11-25", NOTES),  # Improved Moonfire -> Moon and Stars
    104933: ("2026-11-25", NOTES),  # Improved Starfire 5 -> 2 ranks
    104935: ("2026-11-25", NOTES),  # Eclipse +Wrath crit
    104936: ("2026-11-25", NOTES),  # Moonfury -> Dreamstate
    104937: ("2026-11-25", NOTES),  # Moonkin Form +10% Arcane/Nature damage
}
# Duration-only fixes on level-scaled tooltips (keep resolved numbers).
DURATION = {
    105330: ("for 5 min,", "for 60 min,", "2026-11-25", NOTES),  # Oath of Light 60 minutes
}


def grab(text, name):
    i = text.index("window.%s =" % name)
    j = text.index("=", i) + 1
    while text[j] == " ":
        j += 1
    obj, end = json.JSONDecoder().raw_decode(text[j:])
    return obj, j, j + end


def main():
    talents_src = TALENTS.read_text(encoding="utf-8")
    pack, _, _ = grab(talents_src, "WOW_TALENTS")
    by_id = {t["id"]: t for c in pack for tr in c["trees"] for t in tr["talents"]}
    src = TT.read_text(encoding="utf-8")
    names = re.findall(r"window\.(\w+) =", src)
    key = next(n for n in names if n != "WOW_TALENT_TOOLTIPS_META")
    data, a, b = grab(src, key)
    touched = []
    for tid, (when, url) in OVERRIDES.items():
        rec = data.get(str(tid))
        t = by_id.get(tid)
        if not rec or not t:
            continue
        rec["name"] = t["name"]
        rec["maxRank"] = t["maxRank"]
        rec["ranks"] = [{"text": txt} for txt in t["ranks"]]
        rec["hotfix"] = {"date": when, "url": url, "text": "Zephras (hotfix cache applied)"}
        touched.append(t["name"])
    for tid, (old, new, when, url) in DURATION.items():
        rec = data.get(str(tid))
        if not rec:
            continue
        for r in rec["ranks"]:
            r["text"] = r["text"].replace(old, new)
            for lv in list((r.get("byLevel") or {}).keys()):
                r["byLevel"][lv] = r["byLevel"][lv].replace(old, new)
        rec["hotfix"] = {"date": when, "url": url}
        touched.append(rec["name"])
    src = src[:a] + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + src[b:]
    TT.write_text(src, encoding="utf-8")
    print("hotfix text applied:", ", ".join(touched))


if __name__ == "__main__":
    main()
