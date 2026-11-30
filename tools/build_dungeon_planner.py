#!/usr/bin/env python3
"""Build compact dungeon-planner data from site item data + NorgannonDB quests.

Does not invent drop rates, quests, or stats. Sources:
- js/data.js DATA.dungeons (level ranges, zone, faction) already on the site
- data/items/gear.js drop/quest-reward strings (NorgannonDB / Classic-db / Forever)
- NorgannonDB quests.lua (GPL-3.0) for Horde-relevant quests whose zoneOrSort
  is a dungeon area id
- js/gold-farms-data.js notes already on the site: dungeon resets capped at
  5 per hour (20 Nov 2026 hotfix); Scarlet Monastery silk and Maraudon
  orange-to-purple flagged as reset farms

Classic-sourced fields are tagged so the UI can label them.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("/workspace/wow-forever-ahinline")
sys.path.insert(0, str(ROOT / "tools"))
import norgannondb

OUT = ROOT / "js/dungeon-planner-data.js"
GEAR = ROOT / "data/items/gear.js"
DATA_JS = ROOT / "js/data.js"
NORG = Path("/tmp/itemsrc/norgannon")

# Classic AreaTable ids (+ Forever floor ids from NorgannonDB world.lua).
# Shared instances (SM, BRS, Dire Maul, Strat) may list the same quest/drop
# on every wing unless the source string names a wing or a wing-specific boss.
ZONE_IDS = {
    "rfc": [2437],
    "wc": [718],
    "deadmines": [1581, 1518, 10029],
    "sfk": [209, 10014, 10015, 10016, 10017, 10018, 10019],
    "stockade": [717],
    "bfd": [719, 2797, 10020, 10021],
    "gnomer": [721, 10030, 10031, 10032],
    "rfk": [491],
    "sm-gy": [796, 6109, 6386, 10008, 10009, 10010],
    "sm-lib": [796, 6109, 6386, 10008, 10009, 10010],
    "sm-arm": [796, 6109, 6386, 10008, 10009, 10010],
    "sm-cath": [796, 6109, 6386, 10008, 10009, 10010],
    "rfd": [722],
    "uldaman": [1337, 1517, 10033],
    "zf": [1176],
    "mara": [2100, 10000],
    "st": [1417, 1477],
    "brd": [1584, 1585],
    "lbrs": [1583, 10003, 10004, 10005, 10006, 10007],
    "ubrs": [1583, 10003, 10004, 10005, 10006, 10007],
    "dm-east": [2557, 10022, 10023, 10024, 10025, 10026, 10027],
    "dm-west": [2557, 10022, 10023, 10024, 10025, 10026, 10027],
    "dm-north": [2557, 10022, 10023, 10024, 10025, 10026, 10027],
    "scholo": [2057, 6066, 10011, 10012, 10013, 10077, 10078, 10079],
    "strat-live": [2017, 5916, 10001],
    "strat-ud": [2017, 5917, 10001],
}

# Only used when the source text itself names the wing or a wing boss.
WING_HINTS = {
    "sm-gy": [r"graveyard", r"vishas", r"thalnos", r"interrogator", r"bloodmage"],
    "sm-lib": [r"library", r"doan", r"compendium", r"houndmaster loksey"],
    "sm-arm": [r"armory", r"herod", r"scarlet champion"],
    "sm-cath": [r"cathedral", r"whitemane", r"mograine", r"scarlet commander"],
    "lbrs": [r"\blower\b", r"omokk", r"voone", r"wyrmthalak", r"smolderweb", r"gnashjaw"],
    "ubrs": [r"\bupper\b", r"rend blackhand", r"drakkisath", r"the beast", r"pyroguard", r"gyth"],
    "dm-east": [r"\beast\b", r"alzzin", r"pusillin", r"warpwood", r"hydrospawn", r"zevrim"],
    "dm-west": [r"\bwest\b", r"immol.?thar", r"tendris", r"illyanna", r"magister kalendris"],
    "dm-north": [r"\bnorth\b", r"gordok", r"tribute", r"captain kromcrush", r"guard moldar", r"guard fengus", r"guard slip.kik"],
    "strat-live": [r"main gate", r"balnazzar", r"timmy the cruel", r"cannon master", r"archivist galford", r"unforgiven", r"scarlet"],
    "strat-ud": [r"service entrance", r"undead", r"rivendare", r"ramstein", r"nerub.?enkan", r"anastari", r"maleki", r"magistrate barthilas"],
}

FAMILIES = {
    "sm-gy": "sm", "sm-lib": "sm", "sm-arm": "sm", "sm-cath": "sm",
    "lbrs": "brs", "ubrs": "brs",
    "dm-east": "dm", "dm-west": "dm", "dm-north": "dm",
    "strat-live": "strat", "strat-ud": "strat",
}

# Name aliases as they appear in gear.js source strings (site data).
NAME_PATTERNS = {
    "rfc": [r"Ragefire Chasm"],
    "wc": [r"Wailing Caverns"],
    "deadmines": [r"The Deadmines", r"Deadmines"],
    "sfk": [r"Shadowfang Keep"],
    "stockade": [r"The Stockade", r"\bStockade\b"],
    "bfd": [r"Blackfathom Deeps"],
    "gnomer": [r"Gnomeregan"],
    "rfk": [r"Razorfen Kraul"],
    "sm-gy": [r"Scarlet Monastery"],
    "sm-lib": [r"Scarlet Monastery"],
    "sm-arm": [r"Scarlet Monastery"],
    "sm-cath": [r"Scarlet Monastery"],
    "rfd": [r"Razorfen Downs"],
    "uldaman": [r"Uldaman"],
    "zf": [r"Zul'Farrak"],
    "mara": [r"Maraudon"],
    "st": [r"Temple of Atal'Hakkar", r"Sunken Temple", r"The Temple of Atal'Hakkar"],
    "brd": [r"Blackrock Depths"],
    "lbrs": [r"Blackrock Spire"],
    "ubrs": [r"Blackrock Spire"],
    "dm-east": [r"Dire Maul"],
    "dm-west": [r"Dire Maul"],
    "dm-north": [r"Dire Maul"],
    "scholo": [r"Scholomance"],
    "strat-live": [r"Stratholme"],
    "strat-ud": [r"Stratholme"],
}

HORDE_BITS = 2 | 16 | 32 | 128 | 8589934592  # Orc, Undead, Tauren, Troll, Windshaper Skyborne
ALLIANCE_BITS = 1 | 4 | 8 | 64 | 4294967296

HUNTER_STATS = {"agi", "rap", "ap", "hit", "crit"}
ARMOR_SLOTS = {"head", "shoulder", "chest", "wrist", "hands", "waist", "legs", "feet"}
HUNTER_ARMOR = {"leather", "mail"}
RANGED = {"bow", "gun", "crossbow", "thrown"}

RESET_FARMS = {
    "sm-gy": {"id": "scarlet-monastery-silk", "name": "Scarlet Monastery — Silk Cloth"},
    "sm-lib": {"id": "scarlet-monastery-silk", "name": "Scarlet Monastery — Silk Cloth"},
    "sm-arm": {"id": "scarlet-monastery-silk", "name": "Scarlet Monastery — Silk Cloth"},
    "sm-cath": {"id": "scarlet-monastery-silk", "name": "Scarlet Monastery — Silk Cloth"},
    "mara": {"id": "maraudon-orange-purple", "name": "Maraudon orange-to-purple — Mage AoE"},
}

FOREVER_RESETS = {
    "perHour": 5,
    "was": 10,
    "when": "2026-11-20",
    "note": "Blizzard hotfix 20 Nov 2026 caps dungeon resets at 5 per hour (was 10). Already documented on the Gold farms tab.",
    "source": "js/gold-farms-data.js (re-checked 25 Nov 2026 against the 23 Nov list)",
}


QUALITY = {
    0: "poor",
    1: "common",
    2: "uncommon",
    3: "rare",
    4: "epic",
    5: "legendary",
    6: "artifact",
    7: "heirloom",
}

ITEM_INDEX = ROOT / "data/items/index.js"


def _js_payload(path, prefix_hint="="):
    text = path.read_text(encoding="utf-8")
    i = text.find(prefix_hint)
    if i < 0:
        raise ValueError("no payload in " + str(path))
    blob = text[i + 1 :].strip().rstrip(";")
    return json.loads(blob)


def load_site_item_names():
    """Names and qualities from the site item database (index, then gear)."""
    out = {}
    if ITEM_INDEX.exists():
        for it in _js_payload(ITEM_INDEX):
            if not isinstance(it, dict) or it.get("id") is None:
                continue
            name = (it.get("n") or it.get("name") or "").strip()
            if not name:
                continue
            rec = {"name": name, "source": "site-index"}
            q = it.get("q") or it.get("quality")
            if q:
                rec["quality"] = q
            out[int(it["id"])] = rec
    if GEAR.exists():
        # gear.js is window.ITEM_GEAR = [ {...}, ... ]
        text = GEAR.read_text(encoding="utf-8")
        i = text.find("=")
        gear = json.loads(text[i + 1 :].strip().rstrip(";"))
        for it in gear:
            if not isinstance(it, dict) or it.get("id") is None:
                continue
            iid = int(it["id"])
            name = (it.get("name") or "").strip()
            if not name:
                continue
            if iid not in out:
                rec = {"name": name, "source": "site-gear"}
                if it.get("quality"):
                    rec["quality"] = it["quality"]
                out[iid] = rec
            elif not out[iid].get("quality") and it.get("quality"):
                out[iid]["quality"] = it["quality"]
    return out


def load_itemsparse_names():
    """Display_lang from Forever client ItemSparse (wago.tools), if the CSV is present."""
    candidates = [
        Path("/tmp/forever-71139/ItemSparse.csv"),
        Path(os.environ.get("ITEM_SRC") or "") / "ItemSparse.csv",
        Path(os.environ.get("ITEM_SRC") or "") / "forever" / "ItemSparse.csv",
    ]
    path = next((p for p in candidates if p and str(p) != "ItemSparse.csv" and p.exists()), None)
    if not path:
        return {}
    out = {}
    with path.open(newline="", encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                iid = int(row.get("ID") or "")
            except (TypeError, ValueError):
                continue
            name = (row.get("Display_lang") or "").strip()
            if not name:
                continue
            rec = {"name": name, "source": "itemsparse"}
            try:
                qid = int(row.get("OverallQualityID") or "")
            except (TypeError, ValueError):
                qid = None
            if qid in QUALITY:
                rec["quality"] = QUALITY[qid]
            out[iid] = rec
    return out


def load_norgannon_item_names():
    """Packed NorgannonDB items.lua names: R(id, "name", ...). Never invent a name."""
    path = NORG / "items.lua"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    out = {}
    # Packed loader lines. Names are double-quoted; apostrophes are literal.
    for m in re.finditer(r"\bR\((\d+),\"((?:\\\\.|[^\"\\\\])*)\"", text):
        name = m.group(2).replace('\\"', '"').replace("\\\\", "\\")
        name = name.strip()
        if not name:
            continue
        out[int(m.group(1))] = {"name": name, "source": "norgannon-items"}
    return out


def build_name_catalog():
    """Prefer site item data, then ItemSparse Display_lang, then NorgannonDB items.lua."""
    catalog = {}
    layers = [
        ("norgannon-items", load_norgannon_item_names()),
        ("itemsparse", load_itemsparse_names()),
        ("site", load_site_item_names()),
    ]
    # Apply lowest priority first so later layers win.
    for _label, layer in layers:
        for iid, rec in layer.items():
            prev = catalog.get(iid)
            if not prev:
                catalog[iid] = dict(rec)
                continue
            # Higher-priority name wins when both exist and differ; fill quality gaps.
            if rec.get("name") and rec["name"] != prev.get("name"):
                catalog[iid] = dict(rec)
                if not catalog[iid].get("quality") and prev.get("quality"):
                    catalog[iid]["quality"] = prev["quality"]
            else:
                if rec.get("quality") and not prev.get("quality"):
                    prev["quality"] = rec["quality"]
                if rec.get("name"):
                    # Same name: still credit the higher-priority source.
                    prev["source"] = rec.get("source") or prev.get("source")
                    if not prev.get("name"):
                        prev["name"] = rec["name"]
    return catalog


def name_rewards(ids, catalog):
    rewards = []
    for raw in ids:
        iid = int(raw)
        rec = {"id": iid}
        hit = catalog.get(iid)
        if hit and hit.get("name"):
            rec["name"] = hit["name"]
            if hit.get("quality"):
                rec["quality"] = hit["quality"]
            rec["nameSource"] = hit.get("source")
        rewards.append(rec)
    return rewards


def apply_reward_names(payload, catalog):
    named = unnamed = 0
    sources = Counter()
    for d in payload.get("dungeons") or []:
        for q in d.get("quests") or []:
            ids = q.get("rewardIds") or [r.get("id") for r in (q.get("rewards") or []) if r.get("id") is not None]
            rewards = name_rewards(ids, catalog)
            if not rewards:
                continue
            q["rewardIds"] = [r["id"] for r in rewards]
            # Keep the published row compact: drop nameSource from the file.
            published = []
            for r in rewards:
                row = {"id": r["id"]}
                if r.get("name"):
                    row["name"] = r["name"]
                    named += 1
                    sources[r.get("nameSource") or "unknown"] += 1
                    if r.get("quality"):
                        row["quality"] = r["quality"]
                else:
                    unnamed += 1
                published.append(row)
            q["rewards"] = published
    return named, unnamed, sources


def attach_reward_name_notes(payload, named, unnamed, sources):
    note = (
        "Quest reward names come from the site item database, then Forever ItemSparse "
        "Display_lang, then NorgannonDB items.lua. IDs with no name in those sources "
        "stay labelled Item <id>."
    )
    srcs = list(payload.get("sources") or [])
    if not any("Quest reward names" in s for s in srcs):
        srcs.append(note)
    payload["sources"] = srcs
    oms = list(payload.get("omissions") or [])
    old = "Quest rewards are linked only by the item id NorgannonDB lists; their stats come from the Items tab when the id is in the site database."
    new = (
        "Quest rewards keep the NorgannonDB item id, #item-ID link, and hover tooltip. "
        "Names are never invented; unnamed ids stay Item <id>."
    )
    payload["omissions"] = [new if s == old else s for s in oms] or [new]
    payload["rewardNames"] = {
        "named": named,
        "unnamed": unnamed,
        "sources": dict(sources),
    }
    return payload


def load_dungeons():
    text = DATA_JS.read_text(encoding="utf-8")
    m = re.search(r"dungeons:\s*(\[.*?\])\s*,\s*raids:", text, re.S)
    if not m:
        raise SystemExit("DATA.dungeons not found")
    raw = m.group(1)
    raw = re.sub(r'([\{\s,])([A-Za-z_][A-Za-z0-9_]*)\s*:', r'\1"\2":', raw)
    return json.loads(raw)


def load_gear():
    text = GEAR.read_text(encoding="utf-8")
    return json.loads(text[text.find("[") : text.rfind("]") + 1])


def hunt_item(it) -> bool:
    if it.get("quality") in {"poor", "common"}:
        return False
    if it.get("classes") and "Hunter" not in it["classes"]:
        return False
    typ = it.get("type") or ""
    slot = it.get("slot") or ""
    stats = it.get("stats") or {}
    if typ in RANGED or slot == "ranged":
        return True
    if any(k in stats and stats[k] for k in HUNTER_STATS):
        if slot in ARMOR_SLOTS and typ not in HUNTER_ARMOR and typ != "":
            # cloth/plate armor with a stray agi point — skip
            if typ in {"cloth", "plate"}:
                return False
        return True
    return False


def parse_drop_source(src: str):
    """Parse 'Dropped by NAME — ZONE (12.3%)' or similar. Returns dict or None."""
    if not src:
        return None
    m = re.match(
        r"Dropped by (.+?) — (.+?)(?:\s+\(([\d.]+)%\))?\s*$",
        src,
    )
    if m:
        rate = None
        if m.group(3) is not None:
            try:
                rate = float(m.group(3))
            except ValueError:
                rate = None
        return {"by": m.group(1).strip(), "place": m.group(2).strip(), "rate": rate, "kind": "drop"}
    if src.startswith("Quest reward:"):
        return {"quest": src[len("Quest reward:") :].strip(), "kind": "quest"}
    return {"raw": src, "kind": "other"}


def wing_match(dung_id: str, text: str) -> str:
    """Return 'yes', 'no', or 'unknown' for whether text belongs to this wing."""
    fam = FAMILIES.get(dung_id)
    if not fam:
        return "yes"
    text_l = text.lower()
    own = WING_HINTS.get(dung_id) or []
    if any(re.search(p, text_l) for p in own):
        return "yes"
    # If another wing in the same family is named, this isn't ours
    for other, pats in WING_HINTS.items():
        if FAMILIES.get(other) != fam or other == dung_id:
            continue
        if any(re.search(p, text_l) for p in pats):
            return "no"
    return "unknown"


def faction_of_races(races) -> str:
    if not races:
        return "unknown"
    try:
        r = int(races)
    except (TypeError, ValueError):
        return "unknown"
    h = bool(r & HORDE_BITS)
    a = bool(r & ALLIANCE_BITS)
    if h and a:
        return "both"
    if h:
        return "Horde"
    if a:
        return "Alliance"
    return "unknown"


def main():
    dungeons = load_dungeons()
    gear = load_gear()
    print("dungeons", len(dungeons), "gear", len(gear))
    zone_names = norgannondb.load_zone_names(NORG / "world.lua")
    # invert area id -> our dungeon ids
    area_to = defaultdict(list)
    for did, ids in ZONE_IDS.items():
        for zid in ids:
            area_to[zid].append(did)

    print("loading norgannon quests…")
    quests = norgannondb.load_records(NORG / "quests.lua")
    print("quests", len(quests))

    # optional npc names for starters
    starter_ids = set()
    dungeon_quests = []
    for qid, q in quests.items():
        zos = q.get("zoneOrSort")
        if not isinstance(zos, int) or zos not in area_to:
            continue
        fac = faction_of_races(q.get("races"))
        def as_text(v):
            if v is None:
                return ""
            if isinstance(v, list):
                return " ".join(as_text(x) for x in v)
            if isinstance(v, dict):
                return " ".join(as_text(x) for x in v.values())
            return str(v)
        tblock = q.get("text") if isinstance(q.get("text"), dict) else {}
        text = as_text([q.get("name") or "", tblock.get("objectives"), tblock.get("description")])
        starters = ((q.get("starters") or {}).get("npcs") or [])
        starter_ids.update(i for i in starters if isinstance(i, int))
        rewards = []
        items = ((q.get("rewards") or {}).get("items") or [])
        # Norgannon may use [id, ...] or [{id: n}]
        for it in items:
            if isinstance(it, int):
                rewards.append(it)
            elif isinstance(it, dict) and it.get("id"):
                rewards.append(int(it["id"]))
            elif isinstance(it, list) and it and isinstance(it[0], int):
                rewards.append(it[0])
        dungeon_quests.append({
            "id": qid,
            "name": q.get("name") or ("Quest " + str(qid)),
            "level": q.get("level"),
            "minLevel": q.get("minLevel"),
            "faction": fac,
            "zoneOrSort": zos,
            "zoneName": zone_names.get(zos) or "",
            "dungeonIds": list(area_to[zos]),
            "text": text,
            "starters": starters,
            "rewardIds": rewards,
        })
    print("dungeon-zoned quests", len(dungeon_quests))

    npc_names = {}
    if starter_ids:
        print("loading", len(starter_ids), "starter NPCs…")
        recs = norgannondb.load_records(NORG / "npcs.lua", ids=starter_ids)
        for nid, rec in recs.items():
            if rec.get("name"):
                npc_names[nid] = rec["name"]

    # Compile name patterns
    compiled = {did: [re.compile(p, re.I) for p in pats] for did, pats in NAME_PATTERNS.items()}

    drops_by = defaultdict(list)
    seen_pair = set()
    for it in gear:
        src = it.get("source") or ""
        parsed = parse_drop_source(src)
        if not parsed or parsed.get("kind") not in {"drop", "quest"}:
            continue
        if not hunt_item(it):
            continue
        place = (parsed.get("place") or "") + " " + src
        matched_ids = []
        for did, pats in compiled.items():
            if any(p.search(src) for p in pats):
                matched_ids.append(did)
        if not matched_ids:
            continue
        # Wing filter
        kept = []
        unknown_family = None
        for did in matched_ids:
            hit = wing_match(did, place + " " + (it.get("name") or ""))
            if hit == "yes":
                kept.append((did, False))
            elif hit == "unknown" and FAMILIES.get(did):
                kept.append((did, True))
            elif hit == "unknown":
                kept.append((did, False))
        rec_base = {
            "id": it["id"],
            "name": it.get("name"),
            "slot": it.get("slot"),
            "type": it.get("type"),
            "quality": it.get("quality"),
            "reqLevel": it.get("reqLevel"),
            "stats": {k: v for k, v in (it.get("stats") or {}).items() if k in HUNTER_STATS or k in {"str", "sta", "int"}},
            "source": src,
            "sourceType": it.get("sourceType"),
            "statSource": it.get("statSource") or "",
            "forever": bool(it.get("forever")),
        }
        if parsed.get("kind") == "drop":
            rec_base["droppedBy"] = parsed.get("by")
            rec_base["place"] = parsed.get("place")
            if parsed.get("rate") is not None:
                rec_base["rate"] = parsed["rate"]
        else:
            rec_base["quest"] = parsed.get("quest")
        for did, shared in kept:
            key = (did, it["id"], rec_base.get("droppedBy") or rec_base.get("quest") or src)
            if key in seen_pair:
                continue
            seen_pair.add(key)
            rec = dict(rec_base)
            if shared:
                rec["wingUnspecified"] = True
            drops_by[did].append(rec)

    def drop_sort_key(d):
        qrank = {"epic": 0, "rare": 1, "uncommon": 2}.get(d.get("quality"), 9)
        agi = (d.get("stats") or {}).get("agi") or 0
        rate = d.get("rate")
        # don't invent; missing rate sorts last within rarity
        return (qrank, -agi, 0 if rate is not None else 1, d.get("name") or "")

    for did in drops_by:
        drops_by[did].sort(key=drop_sort_key)
        # cap very long trash lists: keep rare+ plus uncommon with agi/rap/ranged, max 16
        kept = []
        for d in drops_by[did]:
            if d.get("quality") in {"rare", "epic"}:
                kept.append(d)
            elif d.get("slot") == "ranged" or d.get("type") in RANGED:
                kept.append(d)
            elif (d.get("stats") or {}).get("agi") or (d.get("stats") or {}).get("rap"):
                kept.append(d)
            if len(kept) >= 16:
                break
        drops_by[did] = kept

    name_catalog = build_name_catalog()
    print("item name catalog", len(name_catalog))

    # Assign quests
    quests_by = defaultdict(list)
    for q in dungeon_quests:
        if q["faction"] not in {"Horde", "both"}:
            continue
        for did in q["dungeonIds"]:
            hit = wing_match(did, q["text"] + " " + q["name"])
            if hit == "no":
                continue
            rec = {
                "id": q["id"],
                "name": q["name"],
                "level": q["level"],
                "minLevel": q["minLevel"],
                "faction": q["faction"],
                "source": "NorgannonDB (GPL-3.0; QuestieDB Forever data)",
            }
            if hit == "unknown" and FAMILIES.get(did):
                rec["wingUnspecified"] = True
            starters = [npc_names[i] for i in q["starters"] if i in npc_names]
            if starters:
                rec["starter"] = starters[0]
            if q["rewardIds"]:
                rec["rewardIds"] = q["rewardIds"]
                rec["rewards"] = name_rewards(q["rewardIds"], name_catalog)
            quests_by[did].append(rec)
    for did in quests_by:
        quests_by[did].sort(key=lambda q: (q.get("level") or 99, q.get("name") or ""))

    out_list = []
    for d in dungeons:
        did = d["id"]
        rec = {
            "id": did,
            "name": d["name"],
            "levelMin": d["levelMin"],
            "levelMax": d["levelMax"],
            "players": d["players"],
            "faction": d["faction"],
            "zone": d["zone"],
            "quests": quests_by.get(did, []),
            "drops": drops_by.get(did, []),
        }
        if did in RESET_FARMS:
            rec["resetFarm"] = RESET_FARMS[did]
        out_list.append(rec)

    payload = {
        "builtAt": "2026-11-30",
        "factionFocus": "Horde",
        "classFocus": "Hunter",
        "resets": FOREVER_RESETS,
        "labels": {
            "classic": "From Classic data, may differ in Forever",
            "foreverQuest": "NorgannonDB (GPL-3.0; QuestieDB Forever data)",
            "itemDrop": "Drop string from this site’s item database (NorgannonDB / Classic-db / Forever client)",
            "wingUnspecified": "The source does not name a wing, so this is listed on every wing of the instance",
        },
        "sources": [
            "Dungeon list, level ranges, and zones: existing site DATA.dungeons (Classic Era ranges already used on the Goals tab).",
            "Horde quests: NorgannonDB quests.lua (GPL-3.0), included when zoneOrSort is that dungeon’s AreaTable id and the race mask includes Horde.",
            "Hunter/agility drops: data/items/gear.js source strings already on this site. Rates are copied from those strings, not invented. Common/poor items and class-restricted non-Hunter pieces are omitted.",
            "Dungeon resets 5 per hour, and the Scarlet Monastery silk / Maraudon orange-to-purple reset-farm flags: js/gold-farms-data.js (20 Nov 2026 hotfix, re-checked 25 Nov 2026).",
        ],
        "omissions": [
            "Quests whose zoneOrSort is not a dungeon area id were not attached, even if the text mentions a dungeon.",
            "Quest rewards are linked only by the item id NorgannonDB lists; their stats come from the Items tab when the id is in the site database.",
            "Wing assignment is only applied when the source text names a wing or a wing-specific boss; otherwise the same row is shown on every wing with a wing-unspecified flag.",
            "Alliance-only quests are omitted (the planner is Horde-focused). Alliance-only instances are still listed.",
            "No maps, portraits, or assets from wow-forever.gg, Wowhead, or wowpedia are used.",
        ],
        "dungeons": out_list,
    }

    named, unnamed, sources = apply_reward_names(payload, name_catalog)
    payload = attach_reward_name_notes(payload, named, unnamed, sources)
    payload["builtAt"] = payload.get("builtAt") or "2026-11-30"
    write_planner(payload)
    nq = sum(len(d["quests"]) for d in out_list)
    nd = sum(len(d["drops"]) for d in out_list)
    print("wrote", OUT, "bytes", OUT.stat().st_size)
    print("quests attached", nq, "drops attached", nd)
    print("reward names: named", named, "unnamed", unnamed, "by source", dict(sources))
    for d in out_list:
        print(f"  {d['id']:12} q={len(d['quests']):3} drops={len(d['drops']):3} {d['name']}")


def write_planner(payload):
    OUT.write_text(
        "window.WOW_DUNGEON_PLANNER = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )


def names_only():
    """Re-resolve reward names on the existing planner file without rebuilding quests/drops."""
    payload = _js_payload(OUT)
    catalog = build_name_catalog()
    print("item name catalog", len(catalog))
    named, unnamed, sources = apply_reward_names(payload, catalog)
    payload["builtAt"] = "2026-11-30"
    payload = attach_reward_name_notes(payload, named, unnamed, sources)
    write_planner(payload)
    print("wrote", OUT, "bytes", OUT.stat().st_size)
    print("reward names: named", named, "unnamed", unnamed, "by source", dict(sources))
    if unnamed:
        left = []
        for d in payload.get("dungeons") or []:
            for q in d.get("quests") or []:
                for r in q.get("rewards") or []:
                    if not r.get("name"):
                        left.append((d["id"], q["id"], r["id"]))
        print("unnamed ids:", left)


if __name__ == "__main__":
    if "--names-only" in sys.argv:
        names_only()
    else:
        main()
