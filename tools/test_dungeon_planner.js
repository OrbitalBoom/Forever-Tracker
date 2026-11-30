const fs = require("fs");
const http = require("http");
const path = require("path");

const ROOT = process.env.FOREVER_ROOT || "/workspace/wow-forever-ahinline";
const PORT = Number(process.env.FOREVER_PORT) || 8840;
const puppeteer = require("/tmp/pptr/node_modules/puppeteer-core");

function mime(f) {
  const ext = path.extname(f).toLowerCase();
  return ({
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".svg": "image/svg+xml",
  })[ext] || "application/octet-stream";
}
const server = http.createServer((req, res) => {
  let urlPath = decodeURIComponent((req.url || "/").split("?")[0]);
  if (urlPath === "/") urlPath = "/index.html";
  const file = path.normalize(path.join(ROOT, urlPath));
  if (!file.startsWith(ROOT)) { res.writeHead(403); res.end(); return; }
  fs.readFile(file, (err, data) => {
    if (err) { res.writeHead(404); res.end("not found"); return; }
    res.writeHead(200, { "content-type": mime(file) });
    res.end(data);
  });
});

let failed = 0;
function fail(msg, extra) { failed++; console.error("FAIL:", msg, extra || ""); }
function ok(msg) { console.log("OK:", msg); }

const HUNTER_STATE = {
  character: { name: "Tracker", race: "Orc", class: "Hunter", spec: "Beast Mastery", level: 29 },
  leveling: { schema: 1, follow: true, race: "Orc", source: "combined", variant: "speedrun", hideDone: false, minLevel: 1, maxLevel: 60, byChar: {}, openxp2NoticeDismissed: true },
};

(async () => {
  await new Promise((r) => server.listen(PORT, r));
  const browser = await puppeteer.launch({
    executablePath: "/usr/bin/google-chrome",
    headless: "new",
    args: ["--no-sandbox", "--disable-gpu", "--window-size=1280,900"],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  await page.goto("about:blank");
  await page.evaluateOnNewDocument((state) => {
    localStorage.setItem("wowForever.tracker.v1", JSON.stringify(state));
  }, HUNTER_STATE);
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#dungeons", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#dungeonPlannerRoot .dp-card", { timeout: 20000 });

  const info = await page.evaluate(() => {
    const root = document.getElementById("dungeonPlannerRoot");
    const cards = [...root.querySelectorAll(".dp-card")];
    const names = cards.map((c) => (c.querySelector("h3") || {}).textContent || "");
    const fit = cards.filter((c) => c.classList.contains("is-fit")).map((c) => (c.querySelector("h3") || {}).textContent);
    const howtoOpen = !!(root.querySelector(".dp-howto") && root.querySelector(".dp-howto").open);
    const openExps = [...root.querySelectorAll(".dp-exp")].filter((d) => d.open).length;
    const resetChip = /Resets 5\/hour/.test(root.textContent);
    const paras = [...root.querySelectorAll(":scope > p")].filter((p) => !p.classList.contains("muted"));
    return {
      tab: document.getElementById("tab-dungeons") && document.getElementById("tab-dungeons").classList.contains("active"),
      cardCount: cards.length,
      names,
      fit,
      howtoOpen,
      openExps,
      resetChip,
      status: (root.querySelector(".dp-status") || {}).textContent || "",
      alwaysParas: paras.map((p) => p.textContent).filter(Boolean),
    };
  });
  if (!info.tab) fail("dungeons tab not active"); else ok("dungeons tab active");
  if (info.cardCount < 1) fail("no dungeon cards"); else ok("cards " + info.cardCount);
  if (!/level 29/.test(info.status)) fail("status should show level 29", info.status); else ok("status shows level 29");
  const expectedFit = ["Shadowfang Keep", "Blackfathom Deeps", "Gnomeregan", "Scarlet Monastery — Graveyard"];
  expectedFit.forEach((n) => {
    if (info.fit.indexOf(n) === -1) fail("expected fit: " + n, info.fit);
    else ok("fits " + n);
  });
  if (info.fit.indexOf("Ragefire Chasm") !== -1) fail("RFC should not fit level 29"); else ok("RFC not highlighted");
  if (info.howtoOpen) fail("howto should be closed"); else ok("howto closed");
  if (info.openExps) fail("expanders should start closed", info.openExps); else ok("drop/quest expanders closed");
  if (!info.resetChip) fail("missing 5/hour reset chip"); else ok("resets 5/hour chip");
  if (info.alwaysParas.length) fail("unexpected always-visible paragraphs", info.alwaysParas); else ok("no always-visible paragraphs");

  // Expand one dungeon, check item links + farm flag
  await page.evaluate(() => {
    const mara = [...document.querySelectorAll(".dp-card")].find((c) => /Maraudon/.test((c.querySelector("h3") || {}).textContent || ""));
    const sm = [...document.querySelectorAll(".dp-card")].find((c) => /Graveyard/.test((c.querySelector("h3") || {}).textContent || ""));
    if (mara) {
      const farm = /Reset farm/.test(mara.textContent);
      mara.dataset._farm = farm ? "1" : "0";
    }
    const card = sm || document.querySelector(".dp-card.is-fit");
    card.querySelectorAll(".dp-exp").forEach((d) => { d.open = true; });
  });
  const detail = await page.evaluate(() => {
    const mara = [...document.querySelectorAll(".dp-card")].find((c) => /Maraudon/.test((c.querySelector("h3") || {}).textContent || ""));
    const sm = [...document.querySelectorAll(".dp-card")].find((c) => /Graveyard/.test((c.querySelector("h3") || {}).textContent || ""));
    const links = [...document.querySelectorAll("#dungeonPlannerRoot a[data-item-id]")];
    return {
      maraFarm: !!(mara && /Reset farm/.test(mara.textContent)),
      smFarm: !!(sm && /Reset farm/.test(sm.textContent)),
      itemLinks: links.length,
      hrefOk: links.slice(0, 3).map((a) => a.getAttribute("href")),
    };
  });
  if (!detail.smFarm) fail("SM Graveyard should be flagged as a reset farm"); else ok("SM reset farm");
  if (detail.itemLinks < 1) fail("no item links in expanded drops"); else ok("item links " + detail.itemLinks);
  if (detail.hrefOk.some((h) => !/^#item-\d+/.test(h || ""))) fail("item hrefs", detail.hrefOk); else ok("item hrefs point at Items tab");

  // All filter should list RFC too, and Maraudon is flagged as a reset farm
  await page.click('[data-dp-filter="all"]');
  const allInfo = await page.evaluate(() => {
    const names = [...document.querySelectorAll("#dungeonPlannerRoot .dp-card h3")].map((h) => h.textContent);
    const mara = [...document.querySelectorAll(".dp-card")].find((c) => /Maraudon$/.test((c.querySelector("h3") || {}).textContent || "") || (c.querySelector("h3") || {}).textContent === "Maraudon");
    return { names, maraFarm: !!(mara && /Reset farm/.test(mara.textContent)), maraName: mara && (mara.querySelector("h3") || {}).textContent };
  });
  if (allInfo.names.indexOf("Ragefire Chasm") === -1) fail("all filter missing RFC", allInfo.names.slice(0, 5)); else ok("all filter shows RFC (" + allInfo.names.length + ")");
  if (!allInfo.maraFarm) fail("Maraudon should be flagged as a reset farm", allInfo.maraName); else ok("Maraudon reset farm");

  // Named quest rewards (not "Reward <id>") — expand Shadowfang Keep quests
  const named = await page.evaluate(() => {
    const sfk = [...document.querySelectorAll(".dp-card")].find((c) =>
      /^Shadowfang Keep$/.test((c.querySelector("h3") || {}).textContent || "")
    );
    if (!sfk) return { missingCard: true };
    const quests = [...sfk.querySelectorAll(".dp-exp")].find((d) =>
      /Horde quests/.test((d.querySelector("summary") || {}).textContent || "")
    );
    if (quests) quests.open = true;
    const links = [...(quests || sfk).querySelectorAll("a[data-item-id]")];
    const texts = links.map((a) => (a.textContent || "").trim());
    const hrefs = links.map((a) => ({
      href: a.getAttribute("href"),
      id: a.getAttribute("data-item-id"),
      text: (a.textContent || "").trim(),
    }));
    const want = [
      "Ghostly Mantle",
      "Tanned Shoulderpads",
      "Bronzed Shoulderguards",
      "Steel-clasped Bracers",
      "Grizzled Boots",
      "Tattered Mittens",
      "Seal of Sylvanas",
    ];
    return {
      missingCard: false,
      texts,
      hrefs,
      rewardIdChips: texts.filter((t) => /^Reward\s+\d+$/.test(t)),
      itemIdChips: texts.filter((t) => /^Item\s+\d+$/.test(t)),
      found: want.filter((n) => texts.indexOf(n) !== -1),
      missing: want.filter((n) => texts.indexOf(n) === -1),
    };
  });
  if (named.missingCard) fail("Shadowfang Keep card missing after All filter");
  else ok("Shadowfang Keep card present");
  if (named.rewardIdChips && named.rewardIdChips.length) {
    fail("Reward <id> chips still rendered", named.rewardIdChips);
  } else ok("no Reward <id> chips on SFK quests");
  if (named.missing && named.missing.length) fail("named SFK rewards missing", named.missing);
  else ok("named SFK rewards render (" + (named.found || []).join(", ") + ")");
  if (named.hrefs && named.hrefs.some((h) => !/^#item-\d+$/.test(h.href || "") || !h.id)) {
    fail("SFK reward hrefs", named.hrefs);
  } else ok("SFK reward links keep #item-ID");
  if (named.itemIdChips && named.itemIdChips.length) {
    fail("unnamed Item <id> chips on SFK", named.itemIdChips);
  } else ok("every SFK reward has a real name");

  // mobile overflow
  await page.setViewport({ width: 390, height: 844, isMobile: true, deviceScaleFactor: 2 });
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#dungeons", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#dungeonPlannerRoot .dp-card", { timeout: 20000 });
  const ov = await page.evaluate(() => {
    const doc = document.documentElement, body = document.body;
    return { sw: Math.max(doc.scrollWidth, body.scrollWidth), cw: doc.clientWidth };
  });
  if (ov.sw > ov.cw + 2) fail("mobile overflow", ov); else ok("no mobile overflow");

  await browser.close();
  server.close();
  if (failed) { console.error(failed + " failed"); process.exit(1); }
  console.log("All dungeon planner tests passed");
})().catch((e) => { console.error(e); process.exit(1); });
