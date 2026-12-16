#!/usr/bin/env python3
"""Replace OpenXP 1.3.66 chapters in leveling-data.js with OpenXP 2.0 (PoleStar).

OpenXP 2.0 (https://github.com/mjared123/OpenXP, tag v2.1.1) is a different
author and licence from OpenXP 1.x: the 1-60 route is PoleStar's
(https://github.com/fitzforge/polestar), both GPL-3.0. RestedXP chapters and
Forever Tracker add-on zone chapters are left in place. Combined routes keep
the RestedXP free prefix and hand off to OpenXP 2.0 around level 22, then
re-splice the add-on zones.

Does not decrypt or import paid RestedXP content.
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path("/workspace/wow-forever-ahinline")
OXP_ROOT = Path("/tmp/src/OpenXP")
LEVELING_JS = ROOT / "js/leveling-data.js"
UIMAP = Path("/tmp/guides/RXPGuides/Scripts/UiMap.1.15.9.69722.csv")
FQ_PATH = Path("/tmp/wowdata/quests/fq-quests.json")
STATS = ROOT / "tools/openxp2-stats.json"

OXP_TAG = "v2.1.1"
OXP_SHA = "7f6d9d7b8e4ca22c89d780e2d4e2e83e01f016e7"
OXP_DATE = "2026-12-15T02:50:33Z"
POLESTAR_SHA = "19bd636e7d6f33231770f6029c76d2d4dfc63798"

COLOR = re.compile(r"\|c[0-9A-Fa-f]{8}")
OXP_COLOR = re.compile(r"\|cOXP_[A-Z]+_")
RXP_COLOR = re.compile(r"\|cRXP_[A-Z]+_")
TEXTURE = re.compile(r"\|T[^|]*\|t")
BAR = re.compile(r"\|r")

KIND_MAP = {
    "accept": "quest",
    "turnin": "quest",
    "complete": "quest",
    "train": "train",
    "vendor": "vendor",
    "buy": "vendor",
    "sell": "vendor",
    "repair": "vendor",
    "fly": "fly",
    "fp": "fp",
    "hearth": "hearth",
    "hs": "hearth",
    "collect": "collect",
    "loot": "collect",
    "grind": "grind",
    "kill": "grind",
    "mob": "grind",
    "goto": "travel",
    "reach": "travel",
    "text": "note",
    "ding": "note",
    "use": "note",
    "target": "note",
}

# Combined handoff: first OpenXP 2.0 chapter at ~22, after the RestedXP free end.
HANDOFF = {
    "Horde": "22-25 Hillsbrad Foothills",
    "Alliance": "22-25 Ashenvale, Wetlands & Stonetalon Mountains",
}

# Add-on zone splice points, retargeted to OpenXP 2.0 chapter names.
SPLICE_AFTER = {
    "Riverglades": {
        "Horde": ["34-36 Stranglethorn Vale"],
        "Alliance": ["35-36 Stranglethorn Vale", "33-35 Stranglethorn Vale"],
    },
    "Shen'dralas": {
        "Horde": ["36-38 Dustwallow Marsh & Desolace", "39-40 Badlands"],
        "Alliance": ["38-39 Badlands & Desolace", "35-36 Desolace"],
    },
    "Mount Hyjal": {
        "Horde": ["55-56 Winterspring", "53-55 Felwood & Western Plaguelands"],
        "Alliance": ["53-56 Winterspring & Eastern Plaguelands", "53-53 Felwood"],
    },
}

STARTS = {
    "Orc": ("OpenXP Leveling (Horde)", "1-12 Durotar", "Orc"),
    "Troll": ("OpenXP Leveling (Horde)", "1-12 Durotar", "Troll"),
    "Undead": ("OpenXP Leveling (Horde)", "1-13 Tirisfal Glades", "Scourge"),
    "Tauren": ("OpenXP Leveling (Horde)", "1-12 Mulgore", "Tauren"),
    "Windshaper Skyborne": ("OpenXP Leveling (Horde)", "1-14 Zephras Isle", "Horde Skyborne"),
    "Human": ("OpenXP Leveling (Alliance)", "1-11 Elwynn Forest", "Human"),
    "Dwarf": ("OpenXP Leveling (Alliance)", "1-14 Dun Morogh", "Dwarf"),
    "Gnome": ("OpenXP Leveling (Alliance)", "1-14 Dun Morogh", "Gnome"),
    "Night Elf": ("OpenXP Leveling (Alliance)", "1-12 Teldrassil", "NightElf"),
    "High Order Skyborne": ("OpenXP Leveling (Alliance)", "1-14 Zephras Isle", "Alliance Skyborne"),
}

RACES = [
    ("Undead", "Horde"),
    ("Orc", "Horde"),
    ("Troll", "Horde"),
    ("Tauren", "Horde"),
    ("Windshaper Skyborne", "Horde"),
    ("Human", "Alliance"),
    ("Dwarf", "Alliance"),
    ("Gnome", "Alliance"),
    ("Night Elf", "Alliance"),
    ("High Order Skyborne", "Alliance"),
]
CLASSES = ["Warrior", "Paladin", "Hunter", "Rogue", "Priest", "Shaman", "Mage", "Warlock", "Druid"]


def clean_text(s: str) -> str:
    if not s:
        return ""
    s = TEXTURE.sub("", s)
    s = OXP_COLOR.sub("", s)
    s = RXP_COLOR.sub("", s)
    s = COLOR.sub("", s)
    s = BAR.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def load_uimap() -> dict[str, str]:
    out = {}
    with UIMAP.open(encoding="utf-8") as f:
        r = csv.DictReader(f)
        for row in r:
            mid = (row.get("ID") or "").strip()
            name = (row.get("Name_lang") or "").strip()
            if mid and name:
                out[mid] = name
    return out


def load_quest_names() -> dict[int, str]:
    names: dict[int, str] = {}
    if FQ_PATH.exists():
        raw = json.loads(FQ_PATH.read_text())
        recs = raw if isinstance(raw, list) else raw.get("quests") or raw.get("data") or []
        if isinstance(raw, dict) and not recs:
            # maybe id -> name or id -> {name}
            for k, v in raw.items():
                try:
                    qid = int(k)
                except (TypeError, ValueError):
                    continue
                if isinstance(v, str):
                    names[qid] = v
                elif isinstance(v, dict):
                    nm = v.get("name") or v.get("title") or v.get("Name")
                    if nm:
                        names[qid] = nm
        else:
            for q in recs:
                if not isinstance(q, dict):
                    continue
                qid = q.get("id") or q.get("questId") or q.get("quest")
                nm = q.get("name") or q.get("title") or q.get("Name")
                if qid and nm:
                    names[int(qid)] = nm
    return names


def level_from_name(name: str) -> int:
    m = re.match(r"^\s*(\d+)\s*-", name or "")
    return int(m.group(1)) if m else 1


def parse_value(raw: str):
    raw = raw.strip()
    if raw.startswith('"') and raw.endswith('"'):
        return raw[1:-1]
    if raw.lower() == "true":
        return True
    if raw.lower() == "false":
        return False
    try:
        if "." in raw:
            return float(raw)
        return int(raw)
    except ValueError:
        return raw


def parse_action(body: str) -> dict | None:
    """Parse `{ "kind", key = value, ... }` into a dict."""
    body = body.strip()
    if body.endswith(","):
        body = body[:-1].strip()
    if not (body.startswith("{") and body.endswith("}")):
        return None
    inner = body[1:-1].strip()
    m = re.match(r'^"([A-Za-z_]+)"\s*,?(.*)$', inner, re.S)
    if not m:
        return None
    kind = m.group(1)
    rest = m.group(2).strip()
    fields = {"kind": kind}
    # key = value pairs; values are string / number / bool
    for fm in re.finditer(r'([A-Za-z_]+)\s*=\s*("(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?|true|false)', rest):
        fields[fm.group(1)] = parse_value(fm.group(2))
    return fields


def extract_actions(step_block: str) -> list[dict]:
    actions = []
    i = 0
    n = len(step_block)
    while i < n:
        j = step_block.find("{", i)
        if j < 0:
            break
        depth = 0
        k = j
        in_str = False
        esc = False
        while k < n:
            c = step_block[k]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        act = parse_action(step_block[j : k + 1])
                        if act:
                            actions.append(act)
                            i = k + 1
                        else:
                            # Not an action table (e.g. the outer step brace). Look inside it.
                            i = j + 1
                        break
            k += 1
        else:
            break
    return actions


def chapter_blocks(text: str) -> list[str]:
    """Top-level guide tables inside OXP.AddGuides({ ... })."""
    start = text.find("OXP.AddGuides({")
    if start < 0:
        return []
    body = text[start + len("OXP.AddGuides({") :]
    # find matching close of AddGuides
    depth = 1
    end = 0
    in_str = False
    esc = False
    for i, c in enumerate(body):
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    body = body[:end]
    # split top-level `{` tables that have name = 
    blocks = []
    i = 0
    n = len(body)
    while i < n:
        j = body.find("{", i)
        if j < 0:
            break
        depth = 0
        k = j
        in_str = False
        esc = False
        while k < n:
            c = body[k]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        block = body[j : k + 1]
                        if re.search(r"\bname\s*=", block) and re.search(r"\bsteps\s*=", block):
                            blocks.append(block)
                        i = k + 1
                        break
            k += 1
        else:
            break
    return blocks


def header_field(block: str, key: str) -> str | None:
    # only in the chapter header, before steps =
    head = block
    msteps = re.search(r"\n\s*steps\s*=", block)
    if msteps:
        head = block[: msteps.start()]
    m = re.search(r'\b' + key + r'\s*=\s*"((?:\\.|[^"\\])*)"', head)
    return m.group(1) if m else None


def split_step_blocks(steps_body: str) -> list[str]:
    blocks = []
    i = 0
    n = len(steps_body)
    while i < n:
        j = steps_body.find("{", i)
        if j < 0:
            break
        depth = 0
        k = j
        in_str = False
        esc = False
        while k < n:
            c = steps_body[k]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        blocks.append(steps_body[j : k + 1])
                        i = k + 1
                        break
            k += 1
        else:
            break
    return blocks


def pick_kind(actions: list[dict]) -> str:
    order = ["accept", "turnin", "complete", "train", "vendor", "buy", "fly", "fp",
             "hearth", "hs", "collect", "loot", "grind", "kill", "goto", "reach", "text"]
    kinds = [a.get("kind") for a in actions]
    for k in order:
        if k in kinds:
            return KIND_MAP.get(k, "note")
    return KIND_MAP.get(kinds[0], "note") if kinds else "note"


def applies_tokens(text: str, race_toks: set[str], class_name: str, faction: str) -> bool:
    """Same idea as the site's levelingApplies, enough for route walking."""
    if not text:
        return True
    class_u = (class_name or "").upper()
    for alt in text.split("/"):
        ok = True
        for entry in re.findall(r"!?[\w]+", alt):
            neg = entry.startswith("!")
            if neg:
                entry = entry[1:]
            if entry == "Undead":
                entry = "Scourge"
            upper = entry.upper()
            if upper in {"FOREVER", "ERA", "CLASSIC", "NONE", "MALE", "FEMALE", "SOD", "SOM",
                         "TBC", "WOTLK", "CATA", "DF", "RETAIL", "MOP", "ENUS", "ENG"}:
                ident = True
            else:
                ident = (
                    upper == class_u
                    or entry in race_toks
                    or entry == faction
                )
            if neg:
                ident = not ident
            if not ident:
                ok = False
                break
        if ok:
            return True
    return False


def race_tokens(race: str, faction: str) -> set[str]:
    toks = {race, faction}
    aliases = {
        "Undead": {"Scourge", "Undead"},
        "Night Elf": {"NightElf", "Night Elf"},
        "Windshaper Skyborne": {"Skyborne", "Horde Skyborne", "Windshaper Skyborne"},
        "High Order Skyborne": {"Skyborne", "Alliance Skyborne", "High Order Skyborne"},
    }
    toks |= aliases.get(race, set())
    return toks


def group_actions(actions: list[dict]) -> list[list[dict]]:
    """Split a lua step by `only` so class/race filters stay on the right rows."""
    if not actions:
        return []
    # Keep original order; start a new group when `only` changes from the previous action's only
    # (missing only stays with the current group if the group already has a specific only? 
    # Better: shared (no only) actions go in every group? That would duplicate goto/text.
    # Put shared actions in a base group, and only-X actions in their own groups.
    # If a step is all shared, one group. If mixed, base group (shared) then one group per only.
    shared = [a for a in actions if not a.get("only")]
    by_only = defaultdict(list)
    for a in actions:
        if a.get("only"):
            by_only[str(a["only"])].append(a)
    if not by_only:
        return [actions]
    groups = []
    if shared:
        groups.append(shared)
    for only, acts in by_only.items():
        # prepend shared goto/text so the filtered row still has coords/context
        prefix = [a for a in shared if a.get("kind") in {"goto", "reach", "text", "target"}]
        groups.append(prefix + acts)
    return groups or [actions]


def compact_groups(actions: list[dict], uimap: dict[str, str], quest_names: dict[int, str],
                   chapter_key: str, step_idx: int, lv: int) -> list[list]:
    rows = []
    for gi, group in enumerate(group_actions(actions)):
        texts = []
        qids = []
        zone = ""
        x = y = None
        when = ""
        tags = []
        for a in group:
            if a.get("only") and not when:
                when = str(a["only"])
            kind = a.get("kind") or ""
            if a.get("text"):
                texts.append(clean_text(str(a["text"])))
            if a.get("quest"):
                try:
                    qids.append(int(a["quest"]))
                except (TypeError, ValueError):
                    pass
            if kind in {"goto", "reach"} or a.get("x") is not None:
                if a.get("x") is not None and x is None:
                    x, y = a.get("x"), a.get("y")
                zid = a.get("zone")
                if zid is not None and not zone:
                    zkey = str(int(zid)) if isinstance(zid, float) and zid == int(zid) else str(zid)
                    zone = uimap.get(zkey) or uimap.get(str(zid)) or ""
            if a.get("optional"):
                tags.append("optional")
        kind = pick_kind(group)
        # Prefer an instruction (Accept / Turn in / Kill / ...) over a bare NPC name.
        title = ""
        instruct = re.compile(
            r"^(Accept|Turn in|Kill|Train|Complete|Go |Fly |Collect|Use |Talk|Reach|Run |Buy |Sell |Set )",
            re.I,
        )
        for cand in texts:
            if cand and instruct.search(cand):
                title = cand
                break
        if not title:
            long = [c for c in texts if c and len(c) >= 20]
            title = long[0] if long else (texts[0] if texts else "")
        qids = list(dict.fromkeys(qids))
        if not title and qids:
            qn = quest_names.get(qids[0])
            if qn:
                first_kind = next((a.get("kind") for a in group if a.get("kind") in {"accept", "turnin", "complete"}), "")
                prefix = {"accept": "Accept ", "turnin": "Turn in ", "complete": ""}.get(first_kind, "")
                title = prefix + qn
        if not title:
            title = kind.title()
        detail = " ".join(t for t in texts[1:] if t) if len(texts) > 1 else ""
        suffix = "" if gi == 0 else f".{gi}"
        sid = f"{chapter_key}:{step_idx}{suffix}"
        row = [
            kind,
            zone or "",
            lv,
            title[:200],
            detail[:400],
            x,
            y,
            "guide" if x is not None else "",
            qids,
            when,
            "|".join(dict.fromkeys(tags)),
            sid,
        ]
        rows.append(row)
    return rows


def parse_guide(path: Path, uimap: dict[str, str], quest_names: dict[int, str]) -> list[dict]:
    text = path.read_text(encoding="utf-8", errors="replace")
    chapters = []
    for block in chapter_blocks(text):
        name = header_field(block, "name")
        group = header_field(block, "group") or "OpenXP Leveling"
        only = header_field(block, "only")
        nxt = header_field(block, "next")
        if not name:
            continue
        msteps = re.search(r"\bsteps\s*=\s*\{", block)
        if not msteps:
            continue
        # body of steps table: from first { after steps = to matching }
        start = block.find("{", msteps.start())
        depth = 0
        end = start
        in_str = False
        esc = False
        for i in range(start, len(block)):
            c = block[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    end = i
                    break
        steps_body = block[start + 1 : end]
        raw_steps = split_step_blocks(steps_body)
        only_slug = (only or "").replace(" ", "_")
        # Unique key when two chapters share group+name (Orc vs Troll 1-12 Durotar).
        chapter_key = f"{group}||{name}"
        if only and only not in {"Horde", "Alliance"}:
            chapter_key = f"{group}||{name}||{only_slug}"
        lv = level_from_name(name)
        rows = []
        for idx, sb in enumerate(raw_steps, start=1):
            # strip the outer { } of the step; extract_actions finds inner action tables
            actions = extract_actions(sb)
            if not actions:
                continue
            rows.extend(compact_groups(actions, uimap, quest_names, chapter_key, idx, lv))
        chapters.append({
            "key": chapter_key,
            "name": name,
            "group": group,
            "only": only or "",
            "next": nxt or "",
            "source": "openxp",
            "stepCount": len(rows),
            "steps": rows,
        })
    return chapters


def chapter_applies(ch: dict, race: str, class_name: str, faction: str) -> bool:
    return applies_tokens(ch.get("only") or "", race_tokens(race, faction), class_name, faction)


def walk_route(chapters: list[dict], start_group: str, start_name: str, start_only: str | None,
               race: str, class_name: str, faction: str) -> list[dict]:
    by_name = defaultdict(list)
    for ch in chapters:
        by_name[ch["name"]].append(ch)
    start = None
    for ch in by_name.get(start_name, []):
        if ch["group"] != start_group:
            continue
        if start_only and (ch.get("only") or "") != start_only:
            continue
        if chapter_applies(ch, race, class_name, faction):
            start = ch
            break
    if not start:
        for ch in by_name.get(start_name, []):
            if chapter_applies(ch, race, class_name, faction):
                start = ch
                break
    if not start:
        return []
    out = [start]
    seen = {start["key"]}
    cur = start
    while cur.get("next"):
        nxt_name = cur["next"]
        nxt = None
        for ch in by_name.get(nxt_name, []):
            if chapter_applies(ch, race, class_name, faction) and ch["key"] not in seen:
                nxt = ch
                break
        if not nxt:
            break
        out.append(nxt)
        seen.add(nxt["key"])
        cur = nxt
    return out


def insert_after(keys: list[str], after_candidates: list[str], new_keys: list[str]) -> tuple[list[str], str | None]:
    names = [(i, k.split("||", 1)[-1].split("||")[0] if "||" in k else k) for i, k in enumerate(keys)]
    # chapter key may be group||name or group||name||only; the display name is the second field
    def display_name(k: str) -> str:
        parts = k.split("||")
        return parts[1] if len(parts) > 1 else k

    idx = None
    matched = None
    for cand in after_candidates:
        for i, k in enumerate(keys):
            if display_name(k) == cand:
                idx = i
                matched = cand
                break
        if idx is not None:
            break
    if idx is None:
        return keys, None
    return keys[: idx + 1] + list(new_keys) + keys[idx + 1 :], matched


def newz_count(chapter_keys, chapters):
    z = {k: 0 for k in ["Zephras Isle", "Riverglades", "Shen'dralas", "Mount Hyjal"]}
    for key in chapter_keys:
        ch = chapters.get(key)
        if not ch:
            continue
        blob = (ch["name"] + " " + " ".join((s[1] or "") + " " + (s[3] or "") for s in ch["steps"][:80])).lower()
        for nz in list(z):
            if nz.lower() in blob or (nz == "Mount Hyjal" and "hyjal" in ch["name"].lower()):
                z[nz] += sum(
                    1 for s in ch["steps"]
                    if nz.lower() in ((s[1] or "") + " " + (s[3] or "") + " " + ch["name"]).lower()
                    or (nz == "Mount Hyjal" and "hyjal" in ((s[1] or "") + " " + ch["name"]).lower())
                )
    return z


def load_leveling():
    text = LEVELING_JS.read_text(encoding="utf-8")
    prefix = "window.WOW_LEVELING = "
    if not text.startswith(prefix):
        raise SystemExit("unexpected leveling-data.js prefix")
    return json.loads(text[len(prefix):].rstrip().rstrip(";"))


def main():
    uimap = load_uimap()
    quest_names = load_quest_names()
    print("uimap", len(uimap), "quest names", len(quest_names), "1411", uimap.get("1411"))

    horde = parse_guide(OXP_ROOT / "OpenXP/Guides/Leveling/Horde/PoleStar-01-60.lua", uimap, quest_names)
    alliance = parse_guide(OXP_ROOT / "OpenXP/Guides/Leveling/Alliance/PoleStar-01-60.lua", uimap, quest_names)
    oxp_chapters = horde + alliance
    print("parsed chapters", "Horde", len(horde), "Alliance", len(alliance),
          "steps", sum(c["stepCount"] for c in oxp_chapters))
    for c in horde[:6]:
        print(" ", c["key"], "only=", c["only"], "next=", c["next"], "steps", c["stepCount"])

    data = load_leveling()
    old_chapters = data["chapters"]

    # Drop previous OpenXP 1.x (and OpenXP 1.x dungeon side) chapters only.
    dropped = [k for k, ch in old_chapters.items() if ch.get("source") in {"openxp", "openxp-dungeon"}]
    for k in dropped:
        del old_chapters[k]
    print("dropped old openxp chapters", len(dropped))

    for ch in oxp_chapters:
        old_chapters[ch["key"]] = {
            "name": ch["name"],
            "group": ch["group"],
            "source": "openxp",
            "stepCount": ch["stepCount"],
            "steps": ch["steps"],
            "only": ch.get("only") or "",
        }

    # Merge any new quest names used by the 2.0 route
    used_names = data.setdefault("questNames", {})
    for ch in oxp_chapters:
        for row in ch["steps"]:
            for q in row[8] or []:
                if q in quest_names:
                    used_names[str(q)] = quest_names[q]

    # Keep existing addon chapters; collect their keys by faction from existing combined routes
    addon_by_fac = {"Horde": [], "Alliance": []}
    # Prefer keys still in chapters
    addon_keys = [k for k, ch in old_chapters.items() if ch.get("source") == "addon"]
    for k in addon_keys:
        # name ends with (Horde) / (Alliance)
        if k.endswith("(Horde)") or "(Horde)" in k:
            addon_by_fac["Horde"].append(k)
        elif k.endswith("(Alliance)") or "(Alliance)" in k:
            addon_by_fac["Alliance"].append(k)
    # preserve previous combined splice groups (ordered)
    prev_splices = {}
    for rid, rec in data["routes"].items():
        if rec.get("source") == "combined" and rec.get("addonSplices"):
            fac = rec.get("faction")
            prev_splices.setdefault(fac, rec["addonSplices"])

    def addon_groups(fac: str) -> list[list[str]]:
        # Use previous splice key lists if present, else group by zone in name
        if fac in prev_splices:
            return [list(s.get("keys") or [s.get("key")] ) for s in prev_splices[fac] if s.get("keys") or s.get("key")]
        groups = defaultdict(list)
        for k in addon_by_fac[fac]:
            name = old_chapters[k]["name"]
            if "Riverglades" in name:
                groups["Riverglades"].append(k)
            elif "Shen" in name:
                groups["Shen'dralas"].append(k)
            elif "Hyjal" in name:
                groups["Mount Hyjal"].append(k)
        return [groups[z] for z in ("Riverglades", "Shen'dralas", "Mount Hyjal") if groups.get(z)]

    # Rebuild routes
    new_routes = {}
    notes = []
    oxp_index = oxp_chapters

    def emit_route(rid, source, variant, race, faction, class_name, keys, handoff_at=None, addon_splices=None, parse_notes=None):
        step_count = sum((old_chapters.get(k) or {}).get("stepCount") or 0 for k in keys)
        quest_refs = 0
        for k in keys:
            ch = old_chapters.get(k)
            if not ch:
                continue
            for row in ch["steps"]:
                quest_refs += len(row[8] or [])
        def display(k):
            parts = k.split("||")
            return parts[1] if len(parts) > 1 else k
        new_routes[rid] = {
            "source": source,
            "variant": variant,
            "race": race,
            "faction": faction,
            "class": class_name or "any",
            "defaultForUser": False,
            "chapters": keys,
            "chapterNames": [display(k) for k in keys if not k.startswith("__handoff__") and not k.startswith("addon||")],
            "handoffAt": handoff_at,
            "stepCount": step_count,
            "questRefs": quest_refs,
            "newZones": newz_count(keys, old_chapters),
            "parseNotes": parse_notes or [],
        }
        if addon_splices is not None:
            new_routes[rid]["addonSplices"] = addon_splices
            # include addon names in chapterNames like the old file
            new_routes[rid]["chapterNames"] = [display(k) for k in keys if not k.startswith("__handoff__")]

    # Keep rxp and mageaoe routes as they are (they should not reference dropped openxp chapters)
    for rid, rec in data["routes"].items():
        if rec.get("source") in {"rxp", "rxp-mage"} or rec.get("source") == "rxp":
            # filter any dangling openxp keys just in case
            keys = [k for k in rec.get("chapters") or [] if k in old_chapters]
            rec = dict(rec)
            rec["chapters"] = keys
            rec["chapterNames"] = [old_chapters[k]["name"] if k in old_chapters else k.split("||")[-1] for k in keys]
            rec["stepCount"] = sum(old_chapters[k]["stepCount"] for k in keys if k in old_chapters)
            new_routes[rid] = rec
        elif rec.get("variant") == "mageaoe" and rec.get("source") == "combined":
            # will rebuild combined below including mage? mageaoe combined used oxp late.
            pass

    # Rebuild openxp + combined (+ combined dungeon / mageaoe)
    # For each race, optionally class-specific if the old pack had them
    race_class_pairs = []
    seen_pairs = set()
    for rid, rec in data["routes"].items():
        pair = (rec.get("race"), rec.get("class") or "any", rec.get("faction"))
        if pair not in seen_pairs:
            seen_pairs.add(pair)
            race_class_pairs.append(pair)
    # ensure every race + Hunter at least
    for race, fac in RACES:
        for cls in (None, "Hunter", "Shaman", "Mage", "Warrior"):
            pair = (race, cls or "any", fac)
            if pair not in seen_pairs:
                seen_pairs.add(pair)
                race_class_pairs.append(pair)

    def oxp_keys_for(race, class_name, faction):
        if race not in STARTS:
            return [], "no start for " + race
        g, n, only = STARTS[race]
        chain = walk_route(oxp_index, g, n, only, race, class_name or "Warrior", faction)
        if not chain:
            return [], "missing OpenXP 2.0 start %s / %s / %s" % (g, n, only)
        return [c["key"] for c in chain], None

    def rxp_prefix(rec):
        """RestedXP chapters that were before the old OpenXP handoff."""
        keys = []
        for k in rec.get("chapters") or []:
            ch = data["chapters"].get(k) if False else old_chapters.get(k)
            # old rec still has original chapter list; use the incoming rec's original from `data`
            pass
        return keys

    # Use original combined routes from the just-loaded `data` — but we already mutated chapters.
    # Re-read original route chapter lists from a backup taken at start:
    # We still have data["routes"] with original keys, and dropped openxp keys are gone from chapters.
    original_routes = data["routes"]

    def original_rxp_prefix(rec):
        keys = []
        for k in rec.get("chapters") or []:
            if k.startswith("addon||"):
                continue
            # Previously openxp chapters were RestedXP Forever Guide ... after handoff
            # RXP prefix = chapters whose source was rxp (still present) until first missing (dropped openxp) or source rxp
            if k in old_chapters and old_chapters[k].get("source") in {"rxp", "rxp-dungeon", "rxp-mage"}:
                keys.append(k)
            elif k not in old_chapters:
                # first dropped openxp chapter — stop
                break
            else:
                # addon already skipped; if we hit something else before handoff, keep going only for rxp
                src = old_chapters.get(k, {}).get("source")
                if src in {"rxp", "rxp-dungeon", "rxp-mage"}:
                    keys.append(k)
                else:
                    break
        return keys

    built_openxp = 0
    built_combined = 0
    splice_errors = []

    # Identify which (race,class,faction,variant) to emit from original routes + standard set
    targets = []
    for rid, rec in original_routes.items():
        targets.append(rec)
    # Also ensure openxp speedrun for every race (class any + Hunter)
    have = {(r.get("source"), r.get("variant"), r.get("race"), r.get("class") or "any") for r in original_routes.values()}
    for race, fac in RACES:
        for variant in ("speedrun", "dungeon"):
            for cls in ("any", "Hunter"):
                key = ("openxp", variant, race, cls)
                if key not in have:
                    targets.append({
                        "source": "openxp", "variant": variant, "race": race,
                        "faction": fac, "class": cls,
                    })
                    have.add(key)
                key2 = ("combined", variant, race, cls)
                if key2 not in have:
                    targets.append({
                        "source": "combined", "variant": variant, "race": race,
                        "faction": fac, "class": cls,
                    })
                    have.add(key2)

    # Dedup by source|variant|race|class using first original rec when present
    by_id = {}
    for rec in targets:
        cls = rec.get("class") or "any"
        rid = "|".join([rec.get("source") or "combined", rec.get("variant") or "speedrun", rec.get("race") or "", ""] )
        # fix
        parts = [rec.get("source") or "combined", rec.get("variant") or "speedrun", rec.get("race") or ""]
        if cls and cls != "any":
            parts.append(cls)
        rid = "|".join(parts)
        if rid not in by_id:
            by_id[rid] = rec
        else:
            # prefer original with chapters
            if rec.get("chapters") and not by_id[rid].get("chapters"):
                by_id[rid] = rec

    for rid, rec in sorted(by_id.items()):
        source = rec.get("source") or "combined"
        variant = rec.get("variant") or "speedrun"
        race = rec.get("race")
        faction = rec.get("faction")
        cls = rec.get("class") or "any"
        class_name = None if cls == "any" else cls
        if source in {"rxp"} or (source not in {"openxp", "combined"}):
            continue
        if variant == "mageaoe" and source == "combined":
            # RXP mage early + OpenXP 2.0 late (same handoff)
            pass

        oxp_keys, err = oxp_keys_for(race, class_name or "Warrior", faction)
        if err:
            notes.append("%s: %s" % (rid, err))
            print("WARN", rid, err)
            continue

        if source == "openxp":
            # Full OpenXP 2.0 1-60. Dungeon variant is the same route (2.0 has no separate dungeon leveling path).
            pn = []
            if variant == "dungeon":
                pn.append("OpenXP 2.0 has no separate dungeon-leveling variant; this uses the same PoleStar 1–60 route.")
            emit_route(rid, "openxp", variant, race, faction, cls, oxp_keys, handoff_at=None, parse_notes=pn)
            built_openxp += 1
            continue

        # combined: RXP prefix + OpenXP 2.0 from handoff chapter
        prefix = original_rxp_prefix(rec)
        if variant == "mageaoe" and not prefix:
            # fall back to any stored chapters that still exist
            prefix = [k for k in (rec.get("chapters") or []) if k in old_chapters and old_chapters[k].get("source") in {"rxp", "rxp-mage"}]
        handoff_name = HANDOFF[faction]
        # start oxp chain at handoff chapter
        try:
            hi = next(i for i, k in enumerate(oxp_keys) if k.split("||")[1] == handoff_name)
        except StopIteration:
            notes.append("%s: handoff chapter %s not in OpenXP 2.0 chain" % (rid, handoff_name))
            print("WARN no handoff", rid, handoff_name)
            late = oxp_keys
            hi = 0
        else:
            late = oxp_keys[hi:]
        keys = prefix + late
        handoff_at = len(prefix) if prefix else None
        pn = []
        if not prefix:
            pn.append("no RestedXP prefix found; OpenXP 2.0 used from the handoff chapter only")
        if variant == "dungeon":
            pn.append("After the RestedXP dungeon prefix, the late route is OpenXP 2.0 (no separate dungeon variant).")

        # Splice add-on zones
        splices = []
        for zone, facmap in SPLICE_AFTER.items():
            # find addon keys for this zone+faction from previous splices or name
            zkeys = []
            if faction in prev_splices:
                for s in prev_splices[faction]:
                    if s.get("zone") == zone:
                        zkeys = [k for k in (s.get("keys") or []) if k in old_chapters]
            if not zkeys:
                for k in addon_by_fac.get(faction, []):
                    if zone.split("'")[0] in old_chapters[k]["name"] or zone in old_chapters[k]["name"]:
                        zkeys.append(k)
            if not zkeys:
                continue
            new_keys, matched = insert_after(keys, facmap.get(faction) or [], zkeys)
            if matched is None:
                splice_errors.append({"route": rid, "zone": zone, "tried": facmap.get(faction)})
                continue
            keys = new_keys
            splices.append({
                "zone": zone,
                "after": matched,
                "key": zkeys[0],
                "keys": zkeys,
                "overlaps": [],
                "window": {"Riverglades": [35, 45], "Shen'dralas": [38, 45], "Mount Hyjal": [55, 60]}[zone],
                "questWindow": {"Riverglades": [35, 45], "Shen'dralas": [38, 45], "Mount Hyjal": [55, 60]}[zone],
            })
        emit_route(rid, "combined", variant, race, faction, cls, keys,
                   handoff_at=handoff_at, addon_splices=splices, parse_notes=pn)
        built_combined += 1

    # Keep any leftover routes we didn't rebuild (rxp already added; skip stale openxp/combined)
    print("built openxp routes", built_openxp, "combined", built_combined, "splice errors", splice_errors)

    # Mark defaultForUser on combined speedrun Undead (same as before) if present
    for rid, rec in new_routes.items():
        rec["defaultForUser"] = bool(
            rec.get("source") == "combined"
            and rec.get("variant") == "speedrun"
            and rec.get("race") == "Undead"
            and (rec.get("class") or "any") == "any"
        )

    # Meta / licences
    meta = data.get("meta") or {}
    meta["builtAt"] = date.today().isoformat()
    meta["defaultSource"] = "combined"
    meta["defaultVariant"] = "speedrun"
    meta["licenses"] = (
        "RestedXP free Forever routes: CC BY-NC-SA 4.0 (personal non-commercial local use; share-alike; credit RestedXP). "
        "OpenXP 2.0 leveling route: GNU General Public License v3.0 (PoleStar 1–60 guides, adapted by OpenXP). "
        "See docs/licenses/OpenXP-2.0-LICENSE and docs/licenses/OpenXP-2.0-NOTICE.md."
    )
    meta["openxp"] = {
        "project": "OpenXP 2.0",
        "tag": OXP_TAG,
        "sha": OXP_SHA,
        "date": OXP_DATE,
        "subject": "Release 2.1.1 (PoleStar 1–60 route; SoupEngine zone guides for the new zones are a separate group and not imported)",
        "url": "https://github.com/mjared123/OpenXP",
        "license": "GPL-3.0",
    }
    meta["polestar"] = {
        "project": "PoleStar",
        "sha": POLESTAR_SHA,
        "url": "https://github.com/fitzforge/polestar",
        "license": "GPL-3.0",
        "note": "OpenXP 2.0's 1–60 route is PoleStar's, converted by tools/import_polestar_route.py. Walking legs are not used.",
    }
    meta["choice"] = (
        "Combined default uses current RestedXP free Forever routes through ~21 Alliance / ~22 Horde, "
        "then OpenXP 2.0 (PoleStar) from 22–25 onward. The OpenXP 1–60 source is the full OpenXP 2.0 / PoleStar "
        "route from level 1 (a different author and licence than OpenXP 1.3.66). "
        "OpenXP 2.0 has no separate dungeon-leveling variant; the Dungeon Guide option keeps the RestedXP dungeon "
        "prefix on Combined, then the same OpenXP 2.0 late route."
    )
    gaps = list(meta.get("gaps") or [])
    # Replace the old "OpenXP 2.0 has not been imported" gap
    gaps = [g for g in gaps if "OpenXP 2.0+" not in g and "OpenXP 1.x (RestedXP-based" not in g]
    gaps.append(
        "OpenXP 2.0 / PoleStar 1–60 does not cover Riverglades, Shen'dralas, or Mount Hyjal; Combined can still include the Forever Tracker add-on chapters for those zones."
    )
    gaps.append(
        "Old OpenXP 1.3.66 step checkboxes cannot be mapped reliably onto OpenXP 2.0 (different author and route). Those checkboxes reset. RestedXP free steps on Combined are unchanged."
    )
    meta["gaps"] = gaps
    meta["attribution"] = (
        "Leveling routes: RestedXP Guides (https://github.com/RestedXP/RXPGuides), CC BY-NC-SA 4.0, for the free Forever chapters; "
        "OpenXP 2.0 (https://github.com/mjared123/OpenXP, GPL-3.0) for the 1–60 route, adapted from PoleStar "
        "(https://github.com/fitzforge/polestar, GPL-3.0, commit %s). OpenXP 2.0 is not affiliated with or endorsed by RestedXP. "
        "Quest names from tyler3497/forever-quests (GPL-3.0) where used. OpenXP 1.x ended at v1.3.66 and is no longer the bundled late route."
        % POLESTAR_SHA
    )
    # dungeonSide no longer points at removed 1.x dungeon chapters
    data["dungeonSide"] = {"Alliance": [], "Horde": []}

    data["meta"] = meta
    data["sources"] = [
        {"id": "combined", "label": "Combined (RestedXP free, then OpenXP 2.0)"},
        {"id": "rxp", "label": "RestedXP free (ends ~21–22)"},
        {"id": "openxp", "label": "OpenXP 2.0 1–60 (PoleStar, GPL-3.0)"},
    ]
    data["coordLabels"] = data.get("coordLabels") or {}
    data["coordLabels"]["guide"] = "From the OpenXP 2.0 / PoleStar guide"
    data["routes"] = new_routes
    data["chapters"] = old_chapters

    LEVELING_JS.write_text(
        "window.WOW_LEVELING = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    stats = {
        "openxpTag": OXP_TAG,
        "openxpSha": OXP_SHA,
        "polestarSha": POLESTAR_SHA,
        "chapters": len(oxp_chapters),
        "openxpRoutes": built_openxp,
        "combinedRoutes": built_combined,
        "droppedOldOpenxpChapters": len(dropped),
        "spliceErrors": splice_errors,
        "notes": notes,
        "sample": {
            "openxp|speedrun|Orc|Hunter": (new_routes.get("openxp|speedrun|Orc|Hunter") or {}).get("chapterNames"),
            "combined|speedrun|Orc|Hunter": (new_routes.get("combined|speedrun|Orc|Hunter") or {}).get("chapterNames"),
            "handoff": (new_routes.get("combined|speedrun|Orc|Hunter") or {}).get("handoffAt"),
            "stepsOpenxp": (new_routes.get("openxp|speedrun|Orc|Hunter") or {}).get("stepCount"),
            "stepsCombined": (new_routes.get("combined|speedrun|Orc|Hunter") or {}).get("stepCount"),
        },
    }
    STATS.write_text(json.dumps(stats, indent=2, ensure_ascii=False))
    print("wrote", LEVELING_JS, "bytes", LEVELING_JS.stat().st_size)
    print("routes", len(new_routes), "chapters", len(old_chapters))
    samp = stats["sample"]
    print("Orc Hunter openxp steps", samp["stepsOpenxp"], "chapters", len(samp["openxp|speedrun|Orc|Hunter"] or []))
    print("Orc Hunter combined steps", samp["stepsCombined"], "handoff", samp["handoff"],
          "chapters", len(samp["combined|speedrun|Orc|Hunter"] or []))
    if samp["combined|speedrun|Orc|Hunter"]:
        names = samp["combined|speedrun|Orc|Hunter"]
        print(" combined start", names[:6], "...")
        print(" combined around handoff", names[max(0, (samp["handoff"] or 0) - 1):(samp["handoff"] or 0) + 3])
        print(" addon in combined", [n for n in names if "River" in n or "Shen" in n or "Hyjal" in n])
    if splice_errors:
        print("SPLICE ERRORS", splice_errors)
    if notes:
        print("NOTES", notes[:20])


if __name__ == "__main__":
    main()
