// Scratch probe: which tile zoom does MapLibre request at each display zoom?
import puppeteer from 'puppeteer-core';
const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const URL = 'http://127.0.0.1:8767/modules/spatial/layers/demo.html';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const browser = await puppeteer.launch({
  executablePath: CHROME, headless: 'new',
  args: ['--no-sandbox', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', '--window-size=1600,1000', '--hide-scrollbars'],
  defaultViewport: { width: 1600, height: 1000, deviceScaleFactor: 1 },
});
const page = await browser.newPage();
let net = [];
const failed = [];
page.on('response', (r) => { const u = r.url(); if (u.endsWith('.png')) net.push(u); });
page.on('requestfailed', (r) => { if (r.url().endsWith('.png')) failed.push([r.url(), r.failure() && r.failure().errorText]); });
await page.goto(URL, { waitUntil: 'domcontentloaded', timeout: 60000 });
await page.waitForFunction(() => window.__D11_LAYERS && window.__D11_LAYERS.isReady === true, { timeout: 120000 });
const idle = async (ms = 9000) => page.evaluate((t) => new Promise((res) => {
  const m = window.__D11_LAYERS.controller.map; let done = false; const fin = () => { if (!done) { done = true; setTimeout(res, 250); } };
  if (m.loaded() && m.areTilesLoaded()) { fin(); return; } m.once('idle', fin); setTimeout(fin, t);
}), ms);
await idle();
const parse = (u) => { const m = u.match(/layers\/([^/]+)\/(\d+)\/(\d+)\/(\d+)\.png/); const v = u.match(/viewshed\/([^/]+)\//); return m ? { layer: m[1] === 'viewshed' ? 'vs-' + (v ? v[1] : '?') : m[1], z: Number(m[2]), x: Number(m[3]), y: Number(m[4]) } : null; };
const summarize = (arr) => { const d = {}; for (const u of arr) { const p = parse(u); if (!p) continue; d[p.layer] = d[p.layer] || {}; d[p.layer][p.z] = (d[p.layer][p.z] || 0) + 1; } return d; };
const out = {};
await page.evaluate(() => { const c = window.__D11_LAYERS.controller; for (const id of ['elevation', 'slope', 'contours', 'hotspots', 'viewshed', 'location_reliability']) c.setLayerVisibility(id, id === 'elevation' || id === 'slope' || id === 'viewshed'); });
await idle();
out.initial = { zoom: await page.evaluate(() => window.__D11_LAYERS.controller.map.getZoom()), count: net.length, byLayer: summarize(net), failed: failed.length };
for (const z of [11, 12, 13, 14, 15]) {
  net = []; failed.length = 0;
  await page.evaluate((zz) => window.__D11_LAYERS.controller.map.jumpTo({ center: [117.105, 36.234], zoom: zz }), z);
  await idle();
  const inView = await page.evaluate((zz) => { const m = window.__D11_LAYERS.controller.map; return { zoom: m.getZoom(), dpr: window.devicePixelRatio, tileSize: m.getStyle().sources['d11b-elevation'].tileSize }; }, z);
  out['z' + z] = { count: net.length, byLayer: summarize(net), failed: failed.length, inView };
}
out.failedSample = failed.slice(0, 5);
console.log(JSON.stringify(out, null, 1));
await browser.close();
