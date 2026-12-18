// Automated verification for character-study.html using headless Chromium + SwiftShader.
// Usage: node tools/verify.mjs [url]   (without url: serves the local file itself)
// Notes: software WebGL runs at ~10 fps, so we wait on simulation state (window.__yan.snapshot())
// rather than wall-clock sleeps, and freeze time (window.__yan.pause) for exact screenshots.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "/tmp/pwtest/node_modules/playwright-core/index.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.dirname(__dirname);
const DOCS = path.join(ROOT, "docs");
fs.mkdirSync(DOCS, { recursive: true });
const HTML_PATH = path.join(ROOT, "character-study.html");
const CHROME = "/root/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

let url = process.argv[2];
let server = null;
if (!url) {
  const html = fs.readFileSync(HTML_PATH);
  server = http.createServer((req, res) => {
    res.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" });
    res.end(html);
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  url = `http://127.0.0.1:${server.address().port}/character-study.html`;
}
console.log("URL:", url);

const browser = await chromium.launch({
  executablePath: CHROME,
  headless: true,
  args: ["--no-sandbox", "--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--disable-dev-shm-usage"],
});

const report = { url, consoleErrors: [], pageErrors: [], failedRequests: [], checks: {}, shots: [] };

async function openPage(viewport, mobile = false) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: mobile ? 2 : 1, isMobile: mobile, hasTouch: mobile });
  const page = await ctx.newPage();
  page.on("console", (m) => { if (m.type() === "error") report.consoleErrors.push(m.text()); });
  page.on("pageerror", (e) => report.pageErrors.push(String(e)));
  page.on("requestfailed", (r) => report.failedRequests.push(r.url()));
  const requests = [];
  page.on("request", (r) => requests.push(r.url()));
  await page.goto(url, { waitUntil: "load" });
  await page.waitForFunction(() => window.__yan && window.__yan.snapshot, null, { timeout: 25000 });
  return { ctx, page, requests };
}

const snap = (page) => page.evaluate(() => window.__yan.snapshot());
const pause = (page, v) => page.evaluate((x) => window.__yan.pause(x), v);

async function waitSnap(page, predSrc, opts = {}) {
  const { timeout = 60000, freeze = false } = opts;
  await page.waitForFunction(({ src, freeze }) => {
    const s = window.__yan.snapshot();
    if (!new Function("s", "return (" + src + ")(s);")(s)) return false;
    if (freeze) window.__yan.pause(true);
    return true;
  }, { src: predSrc, freeze }, { timeout, polling: 25 });
  return await snap(page);
}

async function shot(page, name, selector) {
  const opts = { path: path.join(DOCS, name) };
  if (selector) await (await page.$(selector)).screenshot(opts);
  else await page.screenshot(opts);
  report.shots.push(name);
}
function check(name, ok, detail) {
  report.checks[name] = { ok: !!ok, detail };
  console.log((ok ? "PASS" : "FAIL"), name, detail !== undefined ? JSON.stringify(detail).slice(0, 300) : "");
}

async function canvasStats(page) {
  return await page.evaluate(() => new Promise((resolve) => {
    requestAnimationFrame(() => {
      const glc = document.querySelector("#stage");
      const c = document.createElement("canvas");
      c.width = glc.width; c.height = glc.height;
      const ctx = c.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(glc, 0, 0);
      const d = ctx.getImageData(0, 0, c.width, c.height).data;
      let n = 0, minX = c.width, maxX = -1, minY = c.height, maxY = -1;
      const N = c.width * c.height;
      for (let i = 0, p = 0; i < N; i++, p += 4) {
        if (d[p + 3] > 16) {
          n++;
          const x = i % c.width, y = (i / c.width) | 0;
          if (x < minX) minX = x; if (x > maxX) maxX = x;
          if (y < minY) minY = y; if (y > maxY) maxY = y;
        }
      }
      resolve({ w: c.width, h: c.height, opaque: n, ratio: +(n / N).toFixed(3), bbox: [minX, minY, maxX, maxY] });
    });
  }));
}

async function faceCenter(page) {
  return await page.evaluate(() => {
    const Y = window.__yan, [SW, SH] = Y.rig.size, [FX, FY, FW, FH] = Y.rig.face;
    const c = document.querySelector("#stage"), r = c.getBoundingClientRect();
    const s = 0.92 * Y.state.zoom * Math.min(r.width / SW, r.height / SH);
    return {
      x: r.left + r.width / 2 + (FX + FW / 2 - SW / 2) * s + Y.state.panX,
      y: r.top + r.height / 2 + (FY + FH * 0.4 - SH / 2) * s + Y.state.panY,
    };
  });
}

// ---------------- desktop 1440x900 ----------------
{
  const { ctx, page, requests } = await openPage({ width: 1440, height: 900 });
  await waitSnap(page, "(s) => s.t > 0.3");
  const external = requests.filter((u) => !u.startsWith(url.split("/character-study.html")[0]) && !u.startsWith("data:"));
  check("no-external-requests", external.length === 0, { requests: requests.length, external });

  const s0 = await snap(page);
  const st0 = await canvasStats(page);
  check("boot", s0.canvas[0] > 0 && s0.canvas[1] > 0 && s0.outfit === 0 && !s0.transitioning, { canvas: s0.canvas, t: s0.t });
  check("canvas-drawn", st0.opaque > 80000 && st0.ratio > 0.15 && st0.ratio < 0.85, st0);
  await shot(page, "preview-desktop.png");
  await shot(page, "stage-desktop.png", ".stage-wrap");

  // gaze follows mouse (move right of face center)
  const fc = await faceCenter(page);
  await page.mouse.move(fc.x + 150, fc.y, { steps: 8 });
  const sGaze = await waitSnap(page, "(s) => Math.abs(s.gaze[0]) > 0.4");
  check("gaze-follow-mouse", sGaze.gaze[0] > 0.4 && Math.abs(sGaze.gaze[1]) < 0.15 && sGaze.turn[0] > 0.08,
    { gaze: sGaze.gaze, turn: sGaze.turn });
  await pause(page, true);
  await shot(page, "preview-gaze.png");
  await shot(page, "stage-gaze.png", ".stage-wrap");
  await pause(page, false);
  await page.mouse.move(fc.x - 420, fc.y + 320, { steps: 4 });

  // outfit switch: click 女仆装 (index 1), freeze mid wipe
  const lookBtns = await page.$$("#looks button");
  check("outfit-buttons", lookBtns.length === 4, { count: lookBtns.length });
  await lookBtns[1].click();
  const sMid = await waitSnap(page, "(s) => s.transitioning && s.wipe.active && s.wipe.edge < 1150 && s.wipe.edge > 720 && s.blink[1] > 0.9", { freeze: true });
  const stMid = await canvasStats(page);
  check("wipe-mid-transition", sMid.transitioning && sMid.wipe.active && sMid.wipe.glow > 0.7 && sMid.blink[1] > 0.9 && sMid.outfit === 1,
    { wipe: sMid.wipe, blink: sMid.blink, outfit: sMid.outfit });
  await shot(page, "preview-wipe.png");
  await shot(page, "stage-wipe.png", ".stage-wrap");
  const pressed = await page.evaluate(() => [...document.querySelectorAll("#looks button")].map((b) => b.getAttribute("aria-pressed")));
  check("outfit-aria-pressed", pressed[1] === "true" && pressed[0] === "false", pressed);
  await pause(page, false);
  // queue another pick (水手服 index 3) mid-transition
  await page.evaluate(() => document.querySelectorAll("#looks button")[3].click());
  const sQueued = await waitSnap(page, "(s) => s.transitioning && s.queued === 3");
  check("queue-second-transition", sQueued.outfit === 1 && sQueued.queued === 3, { outfit: sQueued.outfit, queued: sQueued.queued });
  const sDone = await waitSnap(page, "(s) => !s.transitioning && s.outfit === 3 && s.queued === -1", { timeout: 90000 });
  check("outfit-switch-done", !sDone.transitioning && sDone.outfit === 3 && sDone.blink[1] < 0.2, { outfit: sDone.outfit, blink: sDone.blink });
  await shot(page, "preview-outfit-school.png");

  // wink: viewer-left eye closes, right stays open
  await page.click("#winkBtn");
  const sWink = await waitSnap(page, "(s) => s.blink[0] > 0.85 && s.blink[1] < 0.15", { freeze: true });
  check("wink-single-eye", sWink.blink[0] > 0.85 && sWink.blink[1] < 0.15, sWink.blink);
  await shot(page, "preview-wink.png");
  await shot(page, "stage-wink.png", ".stage-wrap");
  await pause(page, false);
  await waitSnap(page, "(s) => s.blink[0] < 0.1 && s.blink[1] < 0.1");

  // natural blink (both eyes)
  await page.evaluate(() => { window.__yan.state.blinkAt = window.__yan.state.t; });
  const sBlink = await waitSnap(page, "(s) => s.blink[0] > 0.9 && s.blink[1] > 0.9", { freeze: true });
  check("blink-both-eyes", sBlink.blink[0] > 0.9 && sBlink.blink[1] > 0.9, sBlink.blink);
  await shot(page, "preview-blink.png");
  await shot(page, "stage-blink.png", ".stage-wrap");
  await pause(page, false);
  await waitSnap(page, "(s) => s.blink[0] < 0.1");

  // smile toggle
  await page.click("#smileBtn");
  const sSmile = await waitSnap(page, "(s) => s.smile > 0.95", { freeze: true });
  check("smile-toggle", sSmile.smile > 0.95, sSmile.smile);
  const pressedSmile = await page.$eval("#smileBtn", (b) => b.getAttribute("aria-pressed"));
  check("smile-aria-pressed", pressedSmile === "true", pressedSmile);
  await shot(page, "preview-smile.png");
  await shot(page, "stage-smile.png", ".stage-wrap");
  await pause(page, false);

  // motions
  await page.click("#act-nod");
  const sNod = await waitSnap(page, "(s) => s.motion === 'nod' && Math.abs(s.turn[1]) > 0.15");
  check("motion-nod", Math.abs(sNod.turn[1]) > 0.15, { turn: sNod.turn });
  await waitSnap(page, "(s) => s.motion === null", { timeout: 60000 });
  await page.click("#act-tilt");
  const sTilt = await waitSnap(page, "(s) => s.motion === 'tilt' && Math.abs(s.tilt) > 0.04");
  check("motion-tilt", Math.abs(sTilt.tilt) > 0.04, { tilt: sTilt.tilt });
  await waitSnap(page, "(s) => s.motion === null", { timeout: 60000 });
  await page.click("#act-breeze");
  const sBreeze = await waitSnap(page, "(s) => { const m = Math.max(...s.hairL.map(Math.abs), ...s.hairR.map(Math.abs)); return s.motion === 'breeze' && m > 10; }", { freeze: true });
  const hairMag = Math.max(...sBreeze.hairL.map(Math.abs), ...sBreeze.hairR.map(Math.abs));
  check("motion-breeze-hair", sBreeze.motion === "breeze" && hairMag > 10, { hairMag: +hairMag.toFixed(1), hairL: sBreeze.hairL, hairR: sBreeze.hairR });
  await shot(page, "preview-breeze.png");
  await shot(page, "stage-breeze.png", ".stage-wrap");
  await pause(page, false);
  await waitSnap(page, "(s) => s.motion === null", { timeout: 90000 });

  // yaw slider
  await page.$eval("#yaw", (el) => { el.value = "70"; el.dispatchEvent(new Event("input", { bubbles: true })); });
  const sYaw = await waitSnap(page, "(s) => s.manualYaw && s.turn[0] > 0.58");
  check("yaw-slider", sYaw.manualYaw && sYaw.turn[0] > 0.58 && Math.abs(sYaw.tilt) > 0.02, { turn: sYaw.turn, tilt: sYaw.tilt });
  await pause(page, true);
  await shot(page, "stage-yaw.png", ".stage-wrap");
  await pause(page, false);
  await page.$eval("#yaw", (el) => { el.value = "0"; el.dispatchEvent(new Event("input", { bubbles: true })); });
  await waitSnap(page, "(s) => Math.abs(s.turn[0]) < 0.05");

  // zoom buttons + mesh
  await page.click("#zoomIn"); await page.click("#zoomIn");
  const sZoom = await waitSnap(page, "(s) => s.zoom > 1.45");
  check("zoom-buttons", sZoom.zoom > 1.45, sZoom.zoom);
  await page.click("#meshBtn");
  const sMesh = await waitSnap(page, "(s) => s.mesh === true");
  check("mesh-toggle", sMesh.mesh === true, sMesh.mesh);
  const stMesh = await canvasStats(page);
  check("canvas-drawn-zoomed", stMesh.opaque > 40000, stMesh);
  await shot(page, "stage-mesh.png", ".stage-wrap");
  await shot(page, "preview-mesh.png");

  // drag pan mode
  await page.click("#modePan");
  const sb = await (await page.$("#stage")).boundingBox();
  const px = sb.x + sb.width / 2, py = sb.y + sb.height / 2;
  await page.mouse.move(px, py);
  await page.mouse.down();
  await page.mouse.move(px + 90, py + 50, { steps: 6 });
  const sPan = await waitSnap(page, "(s) => Math.abs(s.pan[0]) > 50 && Math.abs(s.pan[1]) > 20");
  await page.mouse.up();
  check("drag-pan", Math.abs(sPan.pan[0]) > 50 && Math.abs(sPan.pan[1]) > 20, sPan.pan);

  // reset
  await page.click("#resetBtn");
  const sReset = await waitSnap(page, "(s) => s.outfit === 0 && s.zoom === 1 && s.pan[0] === 0 && s.pan[1] === 0 && !s.mesh && s.dragMode === 'turn' && s.smile < 0.05", { timeout: 60000 });
  check("reset", sReset.outfit === 0 && sReset.zoom === 1 && !sReset.mesh && sReset.dragMode === "turn", { outfit: sReset.outfit, zoom: sReset.zoom, mesh: sReset.mesh, dragMode: sReset.dragMode, smile: sReset.smile });

  // drag turn head
  const fc2 = await faceCenter(page);
  await page.mouse.move(fc2.x + 30, fc2.y + 20);
  await page.mouse.down();
  await page.mouse.move(fc2.x + 170, fc2.y - 20, { steps: 8 });
  const sDrag = await waitSnap(page, "(s) => s.turn[0] > 0.5 && s.turn[1] < -0.05");
  check("drag-turn-head", sDrag.turn[0] > 0.5 && sDrag.turn[1] < -0.05 && sDrag.tilt < -0.015, { turn: sDrag.turn, tilt: sDrag.tilt });
  await pause(page, true);
  await shot(page, "stage-drag-turn.png", ".stage-wrap");
  await pause(page, false);
  await page.mouse.up();
  await waitSnap(page, "(s) => Math.abs(s.turn[0]) < 0.1 && Math.abs(s.turn[1]) < 0.1");

  // theme toggle
  await page.click("#themeBtn");
  const sDark = await waitSnap(page, "(s) => s.theme === 'dark'");
  check("theme-dark", sDark.theme === "dark", sDark.theme);
  await sleep(800);   // let the CSS background transition finish
  await pause(page, true);
  await shot(page, "preview-dark.png");
  await pause(page, false);
  await page.click("#themeBtn");
  await waitSnap(page, "(s) => s.theme === 'light'");

  // wheel zoom
  const sb2 = await (await page.$("#stage")).boundingBox();
  await page.mouse.move(sb2.x + sb2.width / 2, sb2.y + sb2.height / 2);
  await page.mouse.wheel(0, -450);
  const sWheel = await waitSnap(page, "(s) => s.zoom > 1.25");
  check("wheel-zoom", sWheel.zoom > 1.25, sWheel.zoom);
  await page.click("#resetBtn");
  await waitSnap(page, "(s) => s.zoom === 1");

  // about dialog
  await page.click("#aboutBtn");
  await sleep(250);
  const dialogOpen = await page.evaluate(() => document.querySelector("#about").open);
  check("about-dialog", dialogOpen === true, dialogOpen);
  await shot(page, "preview-about.png");
  await page.click("#aboutClose");

  report.desktopRequests = requests.length;
  await ctx.close();
}

// ---------------- mobile 390x844 ----------------
{
  const { ctx, page } = await openPage({ width: 390, height: 844 }, true);
  await waitSnap(page, "(s) => s.t > 0.3");
  const overflow = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth, bw: document.body.scrollWidth }));
  check("mobile-no-horizontal-overflow", overflow.sw <= overflow.iw + 1 && overflow.bw <= overflow.iw + 1, overflow);
  const s0 = await snap(page);
  const stM = await canvasStats(page);
  check("mobile-boot", s0.canvas[0] > 0 && s0.outfit === 0 && stM.opaque > 30000, { canvas: s0.canvas, stats: stM });
  await shot(page, "preview-mobile.png");
  const looks = await page.$$("#looks button");
  await looks[2].click();
  const sMid = await waitSnap(page, "(s) => s.transitioning && s.wipe.active && s.wipe.edge < 1150 && s.wipe.edge > 720", { freeze: true });
  check("mobile-outfit-click", sMid.transitioning && sMid.outfit === 2, { outfit: sMid.outfit, wipe: sMid.wipe });
  await shot(page, "preview-mobile-wipe.png");
  await pause(page, false);
  await waitSnap(page, "(s) => !s.transitioning && s.outfit === 2", { timeout: 60000 });
  // touch drag via mouse pointer events on the stage (turn head / gaze)
  const fcM = await faceCenter(page);
  await page.mouse.move(fcM.x, fcM.y);
  await page.mouse.down();
  await page.mouse.move(fcM.x + 75, fcM.y - 20, { steps: 6 });
  const sTap = await waitSnap(page, "(s) => s.turn[0] > 0.35");
  check("mobile-drag-turn", sTap.turn[0] > 0.35, { turn: sTap.turn, gaze: sTap.gaze });
  await page.mouse.up();
  const overflow2 = await page.evaluate(() => ({ sw: document.documentElement.scrollWidth, iw: window.innerWidth }));
  check("mobile-no-overflow-after", overflow2.sw <= overflow2.iw + 1, overflow2);
  await ctx.close();
}

await browser.close();
if (server) server.close();
report.ok = Object.values(report.checks).every((c) => c.ok) && report.consoleErrors.length === 0 && report.pageErrors.length === 0;
fs.writeFileSync(path.join(DOCS, "verify-report.json"), JSON.stringify(report, null, 2));
console.log("\nCONSOLE ERRORS:", report.consoleErrors);
console.log("PAGE ERRORS:", report.pageErrors);
console.log("FAILED REQUESTS:", report.failedRequests);
console.log(report.ok ? "\nALL CHECKS PASSED" : "\nSOME CHECKS FAILED");
process.exit(report.ok ? 0 : 1);
