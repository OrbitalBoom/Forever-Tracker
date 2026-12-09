#!/usr/bin/env python3
"""Patch data/items with item changes between two Forever client builds.

A full build_items.py run also re-pulls NorgannonDB and Classic sources and can
reshuffle many unrelated records. When only the client build moved, this script
diffs two wago.tools ItemSparse exports and updates just the fields that the
client changed, for items already in the database:

  name (Display_lang), bind (Bonding), sell (SellPrice), buy (BuyPrice)

It never adds stats or invents values; a 0 price is dropped like build_items.py
does. Items that are new in the client are listed but not added.

    python3 tools/items/apply_client_diff.py OLD/ItemSparse.csv NEW/ItemSparse.csv NEW_BUILD
"""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "items"
BIND = {1: "bop", 2: "boe", 3: "bou", 4: "quest"}
ASSIGN = re.compile(r"(window\.\w+(?:\[\d+\])?\s*=\s*)(?=[\[{])")


def load_csv(p):
    with open(p, encoding="utf-8") as f:
        return {r["ID"]: r for r in csv.DictReader(f)}


def iint(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def rewrite(path, fn):
    s = path.read_text(encoding="utf-8")
    out, pos, n = [], 0, 0
    for m in ASSIGN.finditer(s):
        if m.start() < pos:
            continue
        obj, end = json.JSONDecoder().raw_decode(s[m.end():])
        n += fn(obj)
        out.append(s[pos:m.end()])
        out.append(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))
        pos = m.end() + end
    out.append(s[pos:])
    if n:
        path.write_text("".join(out), encoding="utf-8")
    return n


def main(old_csv, new_csv, new_build):
    a, b = load_csv(old_csv), load_csv(new_csv)
    changes = {}
    for k, nb in b.items():
        oa = a.get(k)
        if not oa:
            continue
        c = {}
        if oa["Display_lang"] != nb["Display_lang"] and nb["Display_lang"]:
            c["name"] = nb["Display_lang"]
        if oa["Bonding"] != nb["Bonding"]:
            c["bind"] = BIND.get(iint(nb["Bonding"]))
        if oa["SellPrice"] != nb["SellPrice"]:
            c["sell"] = iint(nb["SellPrice"]) or None
        if oa["BuyPrice"] != nb["BuyPrice"]:
            c["buy"] = iint(nb["BuyPrice"]) or None
        if c:
            changes[int(k)] = c
    new_ids = sorted(set(b) - set(a), key=int)

    def patch_rec(rec, short=False):
        c = changes.get(rec.get("id"))
        if not c:
            return 0
        hit = 0
        for f, v in c.items():
            key = "n" if (short and f == "name") else f
            if short and f != "name":
                continue  # the search index only carries the name
            if f in ("sell", "buy", "bind") and key not in rec and v is None:
                continue
            if v is None:
                if key in rec:
                    del rec[key]
                    hit = 1
            elif rec.get(key) != v:
                rec[key] = v
                hit = 1
        return hit

    total = {}
    total["index.js"] = rewrite(OUT / "index.js", lambda o: sum(patch_rec(r, short=True) for r in o))

    def gear_fn(o):
        n = 0
        for r in o:
            c = changes.get(r.get("id"))
            if not c:
                continue
            for f, v in c.items():
                if f == "name" or f in r:
                    if v is None:
                        r.pop(f, None)
                    else:
                        r[f] = v
                    n += 1
        return n
    total["gear.js"] = rewrite(OUT / "gear.js", gear_fn)
    for p in sorted(OUT.glob("d*.js")):
        total[p.name] = rewrite(p, lambda o: sum(patch_rec(r) for r in o.values()))

    def meta_fn(o):
        prev = o.get("clientBuild") or o.get("clientBuildBase") or "1.60.1.71037"
        o.setdefault("clientBuildBase", o.get("clientBuildBase") or prev)
        o["clientBuild"] = new_build
        o.setdefault("clientPatches", []).append({
            "build": new_build,
            "from": prev,
            "fields": ["name", "bind", "sell", "buy"],
            "items": len(changes),
        })
        return 1
    total["meta.js"] = rewrite(OUT / "meta.js", meta_fn)
    print("client changes", len(changes), "patched", {k: v for k, v in total.items() if v})
    for k, c in sorted(changes.items()):
        print(" ", k, b[str(k)]["Display_lang"], c)
    print("new in client (not added):", [(i, b[i]["Display_lang"]) for i in new_ids])


if __name__ == "__main__":
    main(*sys.argv[1:4])
