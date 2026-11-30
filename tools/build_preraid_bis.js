#!/usr/bin/env node
/* Build a compact pre-raid Beast Mastery Hunter BiS list from this site's
 * item database and the same ITEM_WEIGHTS / itemScore rules the Items tab uses.
 * Does not invent items, stats, or sources. Excludes raid and world-boss sources.
 */
const fs = require("fs");
const vm = require("vm");
const path = require("path");

const ROOT = "/workspace/wow-forever-ahinline";
const OUT = path.join(ROOT, "js/preraid-bis-data.js");

function loadJs(file, ctx) {
  const code = fs.readFileSync(file, "utf8");
  vm.runInContext(code, ctx, { filename: file });
}

const ctx = { window: {}, console, document: { createElement() { return { setAttribute() {}, }; }, head: { appendChild() {} } } };
ctx.window = ctx;
ctx.global = ctx;
vm.createContext(ctx);
loadJs(path.join(ROOT, "js/stat-weights-data.js"), ctx);
loadJs(path.join(ROOT, "js/item-weights.js"), ctx);
loadJs(path.join(ROOT, "data/items/gear.js"), ctx);
loadJs(path.join(ROOT, "data/items/suffixes.js"), ctx);

const IW = ctx.window.ITEM_WEIGHTS;
const GEAR = ctx.window.ITEM_GEAR;
const SUF = ctx.window.ITEM_SUFFIXES;
if (!IW || !GEAR || !SUF) {
  throw new Error("missing ITEM_WEIGHTS / ITEM_GEAR / ITEM_SUFFIXES");
}

const HUNTER = {
  class: "Hunter",
  level: 60,
  race: "Orc",
};
const PROF = {
  armor: ["cloth", "leather", "mail"],
  plateAt: 99,
  mailAt: 40,
  weapons: ["sword", "axe", "dagger", "staff", "polearm", "fist", "bow", "gun", "crossbow", "thrown"],
  dualWield: false,
  twoHand: true,
  shield: false,
  relic: null,
};
const ARMOR = ["cloth", "leather", "mail", "plate"];
const WEAPONS = ["sword", "axe", "mace", "dagger", "staff", "polearm", "fist", "bow", "gun", "crossbow", "wand", "thrown"];
const RELICS = ["libram", "totem", "idol"];

const RAID_OR_WORLD = /Molten Core|Blackwing Lair|Ahn.?Qiraj|Temple of Ahn.?Qiraj|Ruins of Ahn.?Qiraj|Naxxramas|Zul.?Gurub|Onyxia(?:'s)? Lair|Azuregos|Lord Kazzak|Emeriss|Lethon|Taerar|Ysondre|Nightmare Dragon|World Boss|\bKazzak\b|\bSapphiron\b|\bKel.?Thuzad\b|\bRagnaros\b|\bNefarian\b|\bOnyxia\b|\bHakkar\b|\bC.?Thun\b|\bOssirian\b|\bBuru the Gorger\b|\bAyamiss\b|\bMoam\b|\bKurinnaxx\b|\bGeneral Rajaxx\b|\bGolemagg\b|\bMajordomo\b|\bVaelastrasz\b|\bRazorgore\b|\bChromaggus\b|\bEbonroc\b|\bFiremaw\b|\bFlamegor\b|\bBroodlord\b|\bPatchwerk\b|\bThaddius\b|\bLoatheb\b|\bMaexxna\b|\bGrobbulus\b|\bGluth\b|\bHeigan\b|\bNoth the Plaguebringer\b|\bAnub.rekan\b|\bFaerlina\b|\bRazuvious\b|\bGothik\b|\bFour Horsemen\b|\bHorsemen\b|\bThe Green Drake\b|For All To See/i;

const RAID_SET_OR_TEST = /Cryptstalker|Dragonstalker|Giantstalker|Striker's |Bonescythe|Dreamwalker|Frostfire|Plagueheart|Redeemed Soul|Dreadnaught|Conqueror's |Doomcaller|Deathdealer|Stormrage|Netherwind|Nemesis|Judgement |Wrath |Bloodfang|Nightslayer|Cenarion (?:Vestments|Helm|Boots|Spaulders)|Lawbringer|Earthfury|Ten Storms|Transcendence|Vestments of Transcendence|Earthshatter|Darkmantle|Redemption |Cryptstalker|Virtuous |Soulforge|Beastmaster is kept|Feralheart|Sorcerer's |Deathmist|Impanz|Zandalar |Hakkari |Predator's |Maelstrom's Tendril|of the Fallen God|of Unending Life|of the Oracle|of Veiled Shadows|of the Unseen Path|Genesis |Implementor's|the Qiraji|Qiraji |Path of the Conqueror|Path of the Protector|Path of the Invoker|Bronze Dragonflight|Dragonslayer|Nefarius|Lord of Blackrock|Core Marksman|Corehound|Molten Belt|Obsidian Mail|Pix Xizzix|Primal Batskin|Primal Hakkari|Bloodvine|Gurubashi|Critical Testing|Alex's Ring|^\d+ Epic |\bQA\b|zzOLD|TEST ITEM|Test Item|OpTest|Premier Grand Marshal/i;

const ALLIANCE_ONLY = /Highlander's |Sentinel's |Illiyana Moonblaze|Stormpike|Silverwing|Major Malcomb|Samuel Hawke|Gaelden|Thanthaldis/i;

const PVP_RANK = /Field Marshal|Warlord's |General's |Marshal's |Grand Marshal|High Warlord|Lieutenant Commander|Champion's |Knight-Captain|Blood Guard|Legionnaire's |Commander's |Centurion|Knight-Lieutenant/i;

const DUNGEON_PLACE = /Ragefire Chasm|Wailing Caverns|Deadmines|Shadowfang Keep|Stockade|Blackfathom Deeps|Gnomeregan|Razorfen Kraul|Scarlet Monastery|Razorfen Downs|Uldaman|Zul'Farrak|Maraudon|Atal.?Hakkar|Sunken Temple|Blackrock Depths|Blackrock Spire|Dire Maul|Scholomance|Stratholme/i;

function isRaidOrWorldBoss(src, name) {
  const blob = (src || "") + " " + (name || "");
  return RAID_OR_WORLD.test(blob) || RAID_SET_OR_TEST.test(blob);
}

function isTestOrUnsourced(item) {
  const src = item.source || "";
  const typ = item.sourceType || "";
  if (RAID_SET_OR_TEST.test(item.name || "") || RAID_SET_OR_TEST.test(src)) return true;
  if (PVP_RANK.test(item.name || "") || PVP_RANK.test(src)) return true;
  if (ALLIANCE_ONLY.test(item.name || "") || ALLIANCE_ONLY.test(src)) return true;
  if (/^Forever client$/i.test(src) || /^Classic reference$/i.test(src)) return true;
  if (typ === "drop" && /Dropped by /i.test(src) && !DUNGEON_PLACE.test(src) && RAID_OR_WORLD.test(src)) return true;
  if (typ === "drop" && /Dropped by /i.test(src) && !DUNGEON_PLACE.test(src) && !/ — /.test(src)) {
    // No zone in the source string and not a listed dungeon: leave out rather than guess.
    return true;
  }
  if (typ === "drop" && /Dropped by /i.test(src) && / — /.test(src) && !DUNGEON_PLACE.test(src) && isRaidOrWorldBoss(src, item.name)) return true;
  if (typ === "drop" && /Dropped by /i.test(src) && / — /.test(src) && !DUNGEON_PLACE.test(src)) return true;
  return false;
}

function itemFitsSlot(item, slotId) {
  if (slotId === "ranged") {
    if (item.slot !== "ranged") return false;
    const typ = item.type || "";
    return typ === "bow" || typ === "gun" || typ === "crossbow";
  }
  if (slotId === "mainhand") return item.slot === "mainhand" || item.slot === "onehand" || item.slot === "twohand";
  if (slotId === "finger" || slotId === "trinket") return item.slot === slotId;
  return item.slot === slotId;
}

function canUse(item, slotId) {
  if (!itemFitsSlot(item, slotId)) return false;
  if (item.classes && item.classes.length && item.classes.indexOf("Hunter") === -1) return false;
  const typ = item.type || "";
  if (ARMOR.indexOf(typ) !== -1) {
    if (PROF.armor.indexOf(typ) === -1) return false;
    if (typ === "mail" && HUNTER.level < PROF.mailAt) return false;
    // Pre-raid 60 armor slots: leather or mail only (cloth cloaks are slot "back")
    if (["head", "shoulder", "chest", "wrist", "hands", "waist", "legs", "feet"].indexOf(slotId) !== -1) {
      if (typ === "cloth") return false;
    }
  }
  if (typ === "shield") return false;
  if (RELICS.indexOf(typ) !== -1) return false;
  if (typ === "held") return false;
  if (WEAPONS.indexOf(typ) !== -1) {
    if (PROF.weapons.indexOf(typ) === -1) return false;
    if (item.slot === "twohand" && !PROF.twoHand) return false;
  }
  return true;
}

function mergeStats(base, extra) {
  const out = {};
  base = base || {};
  extra = extra || {};
  for (const k of Object.keys(base)) if (typeof base[k] === "number") out[k] = base[k];
  for (const k of Object.keys(extra)) if (typeof extra[k] === "number") out[k] = (out[k] || 0) + extra[k];
  return out;
}

function itemScore(item, weights, extraStats) {
  const s = extraStats ? mergeStats(item.stats || {}, extraStats) : (item.stats || {});
  let score = 0;
  Object.keys(s).forEach(function (k) {
    if (typeof s[k] === "number" && weights[k]) score += s[k] * weights[k];
  });
  if (item.weapon && item.weapon.dps && weights.dps) score += item.weapon.dps * weights.dps;
  return score;
}

function bestSuffix(item, weights) {
  const g = item.suffixGroup;
  if (g == null) return null;
  const raw = SUF.groups[String(g)] || SUF.groups[g] || [];
  let best = null;
  for (let i = 0; i < raw.length; i++) {
    const id = raw[i][0];
    const p = SUF.props[String(id)] || SUF.props[id] || {};
    const stats = p.s || {};
    const score = itemScore(item, weights, stats);
    if (!best || score > best.score) {
      best = { id: id, name: p.n, stats: stats, score: score, src: p.src || "classic" };
    }
  }
  return best;
}

function classifySource(item) {
  const src = item.source || "";
  const typ = item.sourceType || "";
  if (typ === "craft" || /^Crafted\b/i.test(src)) return "crafted";
  if (typ === "quest" || /^Quest reward\b/i.test(src)) return "quest";
  if (typ === "reputation" || /reputation|honored|revered|exalted|friendly with/i.test(src)) return "rep";
  if (typ === "vendor" || /^Vendor\b/i.test(src)) return "vendor";
  if (/Dropped by /i.test(src)) return "dungeon";
  return typ || "other";
}

const SLOTS = [
  { id: "head", label: "Head" },
  { id: "neck", label: "Neck" },
  { id: "shoulder", label: "Shoulder" },
  { id: "back", label: "Back" },
  { id: "chest", label: "Chest" },
  { id: "wrist", label: "Wrist" },
  { id: "hands", label: "Hands" },
  { id: "waist", label: "Waist" },
  { id: "legs", label: "Legs" },
  { id: "feet", label: "Feet" },
  { id: "finger", label: "Finger", count: 2 },
  { id: "trinket", label: "Trinket", count: 2 },
  { id: "mainhand", label: "Main Hand / Two-Hand" },
  { id: "ranged", label: "Ranged" },
];

const pool = GEAR.filter(function (it) {
  if (!it || !it.id) return false;
  if ((it.quality || "") === "poor" || (it.quality || "") === "common") return false;
  if (isRaidOrWorldBoss(it.source || "", it.name || "")) return false;
  if (isTestOrUnsourced(it)) return false;
  if ((it.reqLevel || 0) > 60) return false;
  return true;
});

function pickSlot(slot) {
  const weights = IW.weightsFor("Hunter", "Beast Mastery", slot.id, { level: 60, race: "Orc" });
  const scored = [];
  for (let i = 0; i < pool.length; i++) {
    const it = pool[i];
    if (!canUse(it, slot.id)) continue;
    const suf = bestSuffix(it, weights);
    const score = suf ? suf.score : itemScore(it, weights);
    if (!(score > 0)) continue;
    const name = suf && suf.name ? (it.name + " " + suf.name) : it.name;
    const statSource = it.statSource || "";
    const classicSourced = statSource === "classic-db" || statSource === "wowhead-classic";
    const foreverDerived = statSource === "forever-client-derived";
    scored.push({
      id: it.id,
      name: name,
      baseName: it.name,
      suffix: suf ? { id: suf.id, name: suf.name, src: suf.src } : null,
      score: Math.round(score * 1000) / 1000,
      slot: it.slot,
      type: it.type,
      quality: it.quality,
      reqLevel: it.reqLevel || 0,
      source: it.source || "",
      sourceKind: classifySource(it),
      statSource: statSource,
      classicSourced: classicSourced,
      foreverDerived: foreverDerived,
      forever: !!it.forever,
      pvp: !!it.pvp,
    });
  }
  scored.sort(function (a, b) { return b.score - a.score || a.name.localeCompare(b.name); });
  // Unique by item id (keep best suffix already chosen)
  const uniq = [];
  const seen = new Set();
  for (const row of scored) {
    if (seen.has(row.id)) continue;
    seen.add(row.id);
    uniq.push(row);
  }
  const need = (slot.count || 1) + 2; // best (+ maybe 2nd equipped) + 1-2 alternates
  return { weightsUsed: true, picks: uniq.slice(0, Math.max(need, 5)), allCount: uniq.length };
}

const slotsOut = SLOTS.map(function (slot) {
  const res = pickSlot(slot);
  const picks = res.picks;
  let best, alternates, second;
  if (slot.count === 2) {
    best = picks[0] || null;
    second = picks[1] || null;
    alternates = picks.slice(2, 4);
  } else {
    best = picks[0] || null;
    second = null;
    alternates = picks.slice(1, 3);
  }
  return {
    id: slot.id,
    label: slot.label,
    count: slot.count || 1,
    best: best,
    second: second,
    alternates: alternates,
    considered: res.allCount,
  };
});

const payload = {
  builtAt: "2026-11-27",
  spec: "Beast Mastery",
  class: "Hunter",
  level: 60,
  raceContext: "Orc (weights use this site's Orc racial modifiers where they apply)",
  method: "Ranked with this site's Beast Mastery Hunter stat weights (Pawn Classic/Forever scales, HawsJon / VgerMods Pawn, already used on the Items tab) and the same itemScore formula, including a Hunter melee-weapon stat-stick rule (melee DPS weight 0). Random suffix items use this site's Classic suffix groups; the highest-scoring roll is shown.",
  trust: "If an item's stats in the site database differ from a Classic tooltip, the site numbers are used. Items tagged forever-client-derived had no Classic amount in the build cache, so their stats are calculated from Forever game data.",
  excluded: [
    "Raid sources (Molten Core, Onyxia, Blackwing Lair, Zul'Gurub, Ahn'Qiraj, Naxxramas) and world bosses (Azuregos, Kazzak, the Green Dragons), including raid set names, raid quest rewards, and raid bosses named in a drop string even when the zone is missing.",
    "Honor-rank PvP sets (Field Marshal, Warlord, and the rest) and Alliance-only battleground vendors/sets (Highlander's, Sentinel's, Illiyana Moonblaze, and similar). Horde battleground reputation pieces (Defiler's, Outrider's) are kept and labeled as vendor/reputation.",
    "Poor and common items, cloth armor (except cloaks), plate, shields, maces, wands, relics, thrown weapons, and items with a class restriction that does not include Hunter.",
    "Unsourced 'Forever client' / 'Classic reference' rows, test names (Critical Testing, '90 Epic …'), and ZG island vendor Pix Xizzix.",
    "Upper/Lower Blackrock Spire, Dire Maul, Scholomance, and Stratholme are included: they are dungeons on this site, not raids.",
    "Crafted items whose recipe origin the site does not record were kept, except names that match well-known raid patterns (Core Marksman Rifle, Molten Belt, Obsidian Mail Tunic), which were left out.",
  ],
  omissions: [
    "A published third-party Forever BM Hunter pre-raid guide was not used (no cleanly licensed source was imported). This list is a ranking from this site's item database and Beast Mastery weights, not a copied community BiS guide.",
    "Set bonuses are not scored (the Items tab scorer also scores single items).",
    "Proc and use effects that are not numeric stats on the item are not scored.",
    "Off Hand is omitted: this site's Hunter proficiency has dualWield false and shield false, so a hunter cannot equip an off-hand weapon or shield here.",
    "Alliance-only battleground pieces are omitted because the list is for a Horde character.",
  ],
  weightsSource: (IW.source && (IW.source.label || IW.source.url)) || "See js/stat-weights-data.js / js/item-weights.js",
  slots: slotsOut,
};

fs.writeFileSync(OUT, "window.WOW_PRERAID_BIS = " + JSON.stringify(payload) + ";\n");
console.log("wrote", OUT, "bytes", fs.statSync(OUT).size);
for (const s of slotsOut) {
  const b = s.best ? (s.best.name + " [" + s.best.sourceKind + " / " + s.best.score + "] " + (s.best.source || "").slice(0, 70)) : "(none)";
  const a = (s.alternates || []).map((x) => x.name).join("; ");
  const sec = s.second ? " 2nd=" + s.second.name : "";
  console.log(s.label + "  best=" + b + sec + "  alts=" + a + "  considered=" + s.considered);
}
