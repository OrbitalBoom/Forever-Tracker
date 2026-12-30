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
    113570: ("2026-12-15", "https://news.blizzard.com/en-us/article/24315281/wow-forever-hotfixes-december-15-2026"),  # Iron Will: 5 ranks -> 3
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


# Server hotfixes that neither the client DB2 (wago.tools 1.60.1.71427) nor the
# newest Zephras export (1.60.1.71346) has yet. The tooltip keeps the client
# numbers and shows Blizzard's own line(s) under them. Text is quoted from the
# notes; nothing is recomputed or invented. (class, talent name) -> [(date, line)]
DEC_URL = "https://news.blizzard.com/en-us/article/24315281/wow-forever-hotfixes-december-15-2026"
HOTFIX_LINES = {
    ("Paladin", "Holy Shock"): [("2026-12-15", "Holy Shock base healing before spell power increased by 100%.")],
    ("Paladin", "Oath of Light"): [("2026-12-15", "Oath of Light bonus to Holy Shock increased by 74% (600 at max level, was 345). Bonus to Flash of Light increased by 100% (350 at max level, was 175). Oath of Light no longer has a Mana cost.")],
    ("Paladin", "Infusion of Light"): [("2026-12-15", "Infusion of Light no longer has charges and now decreases the cast time of Holy Light by 1 second for the full 15 seconds.")],
    ("Paladin", "Illumination"): [("2026-12-15", "Illumination: Percentage of base mana cost refunded by this talent increased to 70% (was 50%).")],
    ("Paladin", "Light's Vigil"): [("2026-12-15", "Light's Vigil (all ranks) mana cost reduced by 20%.")],
    ("Priest", "Soul Warding"): [("2026-12-15", "Soul Warding: The Mana discount to Power Word: Shield from this talent has been increased to 60% (was 15%).")],
    ("Priest", "Penance"): [("2026-12-15", "Penance: Base points of healing from this spell have been increased by 100%.")],
    ("Priest", "Power Infusion"): [("2026-12-15", "Power Infusion: This talent now also always applies its effect to the Priest as well as the Priest's target. Power Word: Shield now benefits from Power Infusion.")],
    ("Shaman", "Riptide"): [("2026-12-15", "Riptide cooldown reduced to 8 seconds (was 12). Benefit from spell power increased to 20% per tick (was 10%). Riptide now has an initial tick on application. Riptide's bonus to Chain Heal is increased to 50% (was 25%).")],
    ("Shaman", "Purification"): [("2026-12-15", "Purification now also reduces the cast time of Healing Wave and Chain Heal by 0.1/0.2/0.3/0.4/0.5 seconds.")],
    ("Shaman", "Tidal Focus"): [("2026-12-15", "Tidal Focus now reduces the mana cost of healing spells by 2/4/6/8/10% (was 1/2/3/4/5%).")],
    ("Shaman", "Mana Tide Totem"): [("2026-12-15", "Mana Tide Totem (all ranks) now grants 25% increased Mana.")],
    ("Warrior", "Spearing Strike"): [("2026-12-15", "Spearing Strike now generates 15 Rage (was a cost of 15 Rage) and has a 15 second cooldown (was 20 seconds). It also deals its increased damage against targets that have an active Physical damage Absorb (e.g. Ice Barrier, Mana Shield, Power Word: Shield, and Templar's Bulwark).")],
    ("Warrior", "Mortal Strike"): [("2026-12-15", "Mortal Strike now deals 150% Weapon damage (Was 100%).")],
    ("Warrior", "Enrage"): [("2026-12-15", "Enrage now gives you a 30% chance to deal 2/4/6/8/10% increased Physical damage after being the victim of any damaging attack and a 100% chance to deal 5/10/15/20/25% increased Physical damage after being the victim of a Critical Strike. Lasts 12 seconds.")],
    ("Warrior", "Iron Will"): [("2026-12-15", "Iron Will changed to a 3-point talent granting 5/10/15% duration reduction to Fear and Stun effects (was a 5-point talent granting 3/6/9/12/15% duration reduction). ")],
    ("Mage", "Winter's Chill"): [("2026-12-14", "Winter's Chill's chance to apply with Frostbolt is based on the cast time of the Frostbolt spell compared to the maximum cast time of Frostbolt.")],
    ("Mage", "Ice Barrier"): [("2026-12-11", "Ice Barrier base points of Ranks 1 and 2 increased by 20% and Rank 3 by 10%. Rank 4 unchanged.")],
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
    cls_of = {t["id"]: c["name"] for c in pack for tr in c["trees"] for t in tr["talents"]}
    lines_done = []
    for tid, t in by_id.items():
        key = (cls_of[tid], t["name"])
        rec = data.get(str(tid))
        if key in HOTFIX_LINES and rec:
            rec["hotfixNotes"] = [{"date": d, "text": tx, "url": DEC_URL} for d, tx in HOTFIX_LINES[key]]
            lines_done.append("%s %s" % key)
    missing = [k for k in HOTFIX_LINES if "%s %s" % k not in lines_done]
    print("hotfix lines:", len(lines_done), "missing:", missing)
    src = src[:a] + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + src[b:]
    TT.write_text(src, encoding="utf-8")
    print("hotfix text applied:", ", ".join(touched))


if __name__ == "__main__":
    main()
