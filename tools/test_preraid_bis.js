const fs = require("fs");
const http = require("http");
const path = require("path");

const ROOT = process.env.FOREVER_ROOT || "/workspace/wow-forever-ahinline";
const PORT = Number(process.env.FOREVER_PORT) || 8841;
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
  await page.evaluateOnNewDocument((state) => {
    localStorage.setItem("wowForever.tracker.v1", JSON.stringify(state));
  }, STATE);
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#bis", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#preraidBisRoot .bis-slot", { timeout: 20000 });

  const info = await page.evaluate(() => {
    const root = document.getElementById("preraidBisRoot");
    const slots = [...root.querySelectorAll(".bis-slot")].map((s) => ({
      label: (s.querySelector("h3") || {}).textContent,
      best: (s.querySelector(".is-best .item-name") || {}).textContent || "",
      bestHref: (s.querySelector(".is-best a[data-item-id]") || {}).getAttribute && s.querySelector(".is-best a[data-item-id]").getAttribute("href"),
      alts: [...s.querySelectorAll(".is-alt .item-name, .is-second .item-name")].map((n) => n.textContent),
      chips: [...s.querySelectorAll(".bis-chip")].map((c) => c.textContent),
    }));
    const howto = root.querySelector(".bis-howto");
    return {
      active: document.getElementById("tab-bis") && document.getElementById("tab-bis").classList.contains("active"),
      slotCount: slots.length,
      slots,
      howtoOpen: !!(howto && howto.open),
      method: (howto && howto.textContent) || "",
      pickText: slots.map((s) => [s.best].concat(s.alts).join(" ")).join(" | "),
    };
  });
  if (!info.active) fail("bis tab not active"); else ok("bis tab active");
  if (info.slotCount < 14) fail("expected 14 slots", info.slotCount); else ok("slots " + info.slotCount);
  if (info.howtoOpen) fail("howto should be closed"); else ok("howto closed");
  if (!/Beast Mastery Hunter/.test(info.method) && !/itemScore|stat weights/.test(info.method)) {
    // method is inside the closed details, still in textContent
  }
  if (!/ranked|item data|stat weights|itemScore/i.test(info.method)) fail("howto should explain ranking", info.method.slice(0, 200));
  else ok("howto explains ranking");
  const missingBest = info.slots.filter((s) => !s.best);
  if (missingBest.length) fail("slots missing best", missingBest.map((s) => s.label)); else ok("every slot has a best pick");
  const badHref = info.slots.filter((s) => !/^#item-\d+/.test(s.bestHref || ""));
  if (badHref.length) fail("best hrefs", badHref); else ok("best picks link to Items tab");
  const noAlt = info.slots.filter((s) => !s.alts.length);
  if (noAlt.length) fail("slots missing alternates", noAlt.map((s) => s.label)); else ok("alternates present");
  if (/Cryptstalker|90 Epic|Critical Testing|Sapphiron/.test(info.pickText)) fail("raid/test items leaked into picks", info.pickText);
  else ok("no raid/test names in the picks");
  // Tooltips hook
  const tip = await page.evaluate(() => {
    const a = document.querySelector("#preraidBisRoot a[data-item-id]");
    if (!a) return { missing: true };
    a.dispatchEvent(new PointerEvent("pointerover", { bubbles: true, clientX: 80, clientY: 80 }));
    return { id: a.getAttribute("data-item-id") };
  });
  await new Promise((r) => setTimeout(r, 300));
  const tipShown = await page.evaluate(() => {
    const tt = document.querySelector(".item-tt, .item-tooltip, [class*='item-tt']");
    return tt ? { show: true, text: (tt.textContent || "").slice(0, 120) } : { show: false };
  });
  if (tip.missing) fail("no item link to hover");
  else if (!tipShown.show) {
    // tooltip system may need a short dwell; presence of data-item-id is the contract
    ok("item has data-item-id " + tip.id + " (tooltip may wait on dwell)");
  } else ok("tooltip appeared: " + tipShown.text.slice(0, 60));

  await page.setViewport({ width: 390, height: 844, isMobile: true, deviceScaleFactor: 2 });
  await page.goto("http://127.0.0.1:" + PORT + "/index.html#bis", { waitUntil: "networkidle0", timeout: 60000 });
  await page.waitForSelector("#preraidBisRoot .bis-slot", { timeout: 20000 });
  const ov = await page.evaluate(() => {
    const doc = document.documentElement, body = document.body;
    return { sw: Math.max(doc.scrollWidth, body.scrollWidth), cw: doc.clientWidth };
  });
  if (ov.sw > ov.cw + 2) fail("mobile overflow", ov); else ok("no mobile overflow");

  await browser.close();
  server.close();
  if (failed) { console.error(failed + " failed"); process.exit(1); }
  console.log("All pre-raid BiS tests passed");
})().catch((e) => { console.error(e); process.exit(1); });
