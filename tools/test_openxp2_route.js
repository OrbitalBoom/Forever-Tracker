const fs = require("fs");
const http = require("http");
const path = require("path");

const ROOT = process.env.FOREVER_ROOT || "/workspace/wow-forever-ahinline";
const PORT = Number(process.env.FOREVER_PORT) || 8842;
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

const STATE = {
  character: { name: "Tracker", race: "Orc", class: "Hunter", spec: "Beast Mastery", level: 29 },
  leveling: { schema: 1, follow: true, race: "Orc", source: "combined", variant: "speedrun", hideDone: false, minLevel: 1, maxLevel: 60, byChar: {} },
};

(async () => {
  // License files exist in the repo
  const lic = path.join(ROOT, "docs/licenses/OpenXP-2.0-LICENSE");
  const notice = path.join(ROOT, "docs/licenses/OpenXP-2.0-NOTICE.md");
  if (!fs.existsSync(lic)) fail("missing OpenXP 2.0 LICENSE"); else ok("LICENSE present");
  if (!fs.existsSync(notice)) fail("missing OpenXP 2.0 NOTICE"); else ok("NOTICE present");
  const licText = fs.readFileSync(lic, "utf8");
  if (!/GNU GENERAL PUBLIC LICENSE/.test(licText) || !/version 3/.test(licText.toLowerCase())) fail("LICENSE is not GPL-3");
  else ok("LICENSE is GPL-3");

  await new Promise((r) => server.listen(PORT, r));
  const browser = await puppeteer.launch({
    executablePath: "/usr/bin/google-chrome",
    headless: "new",
    args: ["--no-sandbox", "--disable-gpu", "--window-size=1280,900"],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1280, height: 900 });
  await page.evaluateOnNewDocument((state) => {
    localStorage.setItem("wowForever.tracker.v1", JSON.stringify(state));
  }, STATE);
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#leveling", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#levelingRoot", { timeout: 20000 });

  const pack = await page.evaluate(() => {
    const L = window.WOW_LEVELING || {};
    const oxp = L.routes["openxp|speedrun|Orc|Hunter"] || {};
    const comb = L.routes["combined|speedrun|Orc|Hunter"] || {};
    const ch0 = (oxp.chapters || [])[0];
    const chapter = (L.chapters || {})[ch0] || {};
    return {
      tag: L.meta && L.meta.openxp && L.meta.openxp.tag,
      license: L.meta && L.meta.openxp && L.meta.openxp.license,
      attr: L.meta && L.meta.attribution,
      sources: (L.sources || []).map((s) => s.id + ":" + s.label),
      oxpNames: oxp.chapterNames || [],
      oxpSteps: oxp.stepCount,
      oxpFirstKey: ch0,
      oxpFirstSrc: chapter.source,
      oxpFirstSteps: (chapter.steps || []).length,
      combNames: comb.chapterNames || [],
      combHandoff: comb.handoffAt,
      combSteps: comb.stepCount,
    };
  });
  if (pack.tag !== "v2.0.11") fail("expected OpenXP v2.0.11", pack.tag); else ok("OpenXP tag v2.0.11");
  if (pack.license !== "GPL-3.0") fail("expected GPL-3.0", pack.license); else ok("meta license GPL-3.0");
  if (!/PoleStar/i.test(pack.attr || "") || !/GPL-3/.test(pack.attr || "")) fail("attribution missing PoleStar/GPL", pack.attr); else ok("attribution names PoleStar and GPL");
  if (!pack.oxpNames[0] || pack.oxpNames[0] !== "1-12 Durotar") fail("OpenXP route should start 1-12 Durotar", pack.oxpNames.slice(0, 3));
  else ok("OpenXP 1–60 starts at 1-12 Durotar");
  if (pack.oxpFirstSrc !== "openxp") fail("first chapter source", pack.oxpFirstSrc); else ok("first chapter is openxp");
  if (pack.oxpFirstSteps < 10) fail("empty OpenXP chapter", pack.oxpFirstSteps); else ok("OpenXP first chapter has " + pack.oxpFirstSteps + " steps");
  if (pack.combNames[0] !== "1-6 Durotar") fail("combined should keep RXP 1-6 Durotar", pack.combNames.slice(0, 3));
  else ok("combined keeps RestedXP 1-6 Durotar");
  if (pack.combNames[pack.combHandoff] !== "22-25 Hillsbrad Foothills") fail("handoff chapter", pack.combNames[pack.combHandoff], pack.combHandoff);
  else ok("combined hands off at 22-25 Hillsbrad Foothills");
  if (pack.combSteps < 2000) fail("combined step count low", pack.combSteps); else ok("combined steps " + pack.combSteps);

  const ui = await page.evaluate(() => {
    const root = document.getElementById("levelingRoot");
    const notice = document.getElementById("openxp2Notice");
    const credit = root.querySelector(".route-credit");
    const step = root.querySelector(".route-step, .current-step");
    return {
      notice: !!(notice && /OpenXP 2\.0/.test(notice.textContent)),
      creditClosed: !!(credit && !credit.open),
      creditText: credit ? credit.textContent : "",
      hasStep: !!step,
      sourceOpts: [...root.querySelectorAll("#levelingSource option")].map((o) => o.textContent),
    };
  });
  if (!ui.notice) fail("missing dismissible OpenXP 2.0 reset notice"); else ok("reset notice visible");
  if (!ui.creditClosed) fail("licence expander should start closed"); else ok("licence expander closed");
  if (!/GPL-3/.test(ui.creditText)) fail("credit missing GPL", ui.creditText.slice(0, 200)); else ok("site credits GPL-3.0");
  if (!ui.sourceOpts.some((s) => /OpenXP 2\.0/.test(s))) fail("source dropdown", ui.sourceOpts); else ok("source dropdown names OpenXP 2.0");
  if (!ui.hasStep) fail("no current/route step rendered"); else ok("route steps render");

  // Dismiss notice
  await page.click("#openxp2NoticeDismiss");
  const gone = await page.evaluate(() => !document.getElementById("openxp2Notice"));
  if (!gone) fail("notice did not dismiss"); else ok("notice dismisses");

  // Dashboard next steps still work
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#dashboard", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#dashRouteCard", { timeout: 20000 });
  const dash = await page.evaluate(() => {
    const card = document.getElementById("dashRouteCard");
    const text = card ? card.textContent : "";
    const items = card ? card.querySelectorAll("li, .route-step, p, h4").length : 0;
    return { text: text.slice(0, 400), items, hasNext: /Next steps on your route/.test(text), empty: /No open steps/.test(text) };
  });
  if (!dash.hasNext) fail("dashboard route card missing", dash.text); else ok("dashboard has next-steps card");
  if (dash.empty) fail("dashboard has no open steps", dash.text); else ok("dashboard shows next route steps");

  await browser.close();
  server.close();
  if (failed) { console.error(failed + " failed"); process.exit(1); }
  console.log("All OpenXP 2.0 route tests passed");
})().catch((e) => { console.error(e); process.exit(1); });
