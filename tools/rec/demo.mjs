// Deterministic demo recorder for the Namma Space viewer.
// Virtual clock: requestAnimationFrame, performance.now and (after load) setTimeout run on simulated time,
// so every frame is exactly 1/30 s apart regardless of how slow screenshots are.
// usage: node demo.mjs <scene> <outdir> "<jumpQuery>" "<routeQuery>"
import puppeteer from 'puppeteer-core';
import fs from 'node:fs';

const [scene, out, qJump, qRoute] = process.argv.slice(2);
const FPS = 30, W = 1280, H = 720;
fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: '/usr/bin/brave-browser', headless: 'new',
  args: ['--ignore-gpu-blocklist', '--enable-gpu', '--use-angle=vulkan', '--enable-features=Vulkan', '--no-sandbox', `--window-size=${W},${H}`],
});
const page = await browser.newPage();
await page.setViewport({ width: W, height: H });
page.on('pageerror', (e) => console.log('PAGE ERROR', e.message));
await page.evaluateOnNewDocument(() => {
  let t = 0; let rafQ = []; let timers = []; let fake = false;
  const realNow = performance.now.bind(performance);
  window.requestAnimationFrame = (cb) => { rafQ.push(cb); return rafQ.length; };
  performance.now = () => (fake ? t : realNow());
  const realST = window.setTimeout.bind(window);
  window.setTimeout = (fn, ms = 0, ...a) => fake ? (timers.push({ at: t + ms, fn: () => fn(...a) }), timers.length) : realST(fn, ms, ...a);
  window.__startClock = () => { t = realNow(); fake = true; };
  window.__advance = (ms) => {
    t += ms;
    const due = timers.filter((x) => x.at <= t); timers = timers.filter((x) => x.at > t); due.forEach((x) => x.fn());
    const q = rafQ; rafQ = []; q.forEach((cb) => cb(t));
  };
  // while loading, keep rAF alive on real time
  const pump = () => { if (!fake) { const q = rafQ; rafQ = []; q.forEach((cb) => cb(realNow())); } realST(pump, 30); };
  realST(pump, 30);
});
await page.goto(`http://localhost:5173/?scene=${scene}`, { waitUntil: 'load' });
await page.waitForFunction('window.__namma && window.__namma.ready && document.getElementById("enter").style.display === "block"', { timeout: 180000, polling: 300 });
await page.evaluate(() => window.__startClock());

let n = 0;
const snap = async () => {
  await page.evaluate((ms) => window.__advance(ms), 1000 / FPS);
  await page.screenshot({ path: `${out}/f${String(n++).padStart(5, '0')}.jpg`, type: 'jpeg', quality: 90 });
};
const hold = async (s) => { for (let i = 0; i < s * FPS; i++) await snap(); };
const turn = async (s, rad) => {
  const k = s * FPS;
  for (let i = 0; i < k; i++) {
    await page.evaluate((d) => { const c = window.__namma.camera; window.__namma.setView(c.position.x, c.position.z, c.rotation.y + d); }, rad / k);
    await snap();
  }
};
const type = async (txt) => {
  await page.evaluate(() => document.getElementById('q').focus());
  for (let i = 1; i <= txt.length; i++) {
    await page.evaluate((t) => window.__namma.search(t), txt.slice(0, i));
    await hold(0.12);
  }
};

// 1. loading gate -> enter
await hold(1.5);
await page.evaluate(() => { document.getElementById('gate').style.display = 'none'; });
// 2. look around at the start
await turn(2.5, 0.9); await turn(2.0, -0.9);
// 3. search and jump
await type(qJump); await hold(1.0);
const j = await page.evaluate(() => window.__namma.search(document.getElementById('q').value));
console.log(scene, 'jump results:', j.slice(0, 4));
await page.evaluate(() => window.__namma.jump(0)); await hold(1.0);
await turn(1.5, 0.35); await turn(1.2, -0.35);
// 4. search and route around obstacles
await page.evaluate(() => window.__namma.search(''));
await type(qRoute); await hold(1.0);
const r = await page.evaluate(() => window.__namma.search(document.getElementById('q').value));
console.log(scene, 'route results:', r.slice(0, 4));
await page.evaluate(() => window.__namma.goTo(0)); await hold(2.2);
console.log(scene, 'route:', JSON.stringify(await page.evaluate(() => window.__namma.route)));
// 5. walk the route
await page.evaluate(() => window.__namma.walk());
for (let i = 0; i < 10 * FPS; i++) {
  await snap();
  const walking = await page.evaluate(() => window.__namma.route && performance.now && true);
  if (!walking) break;
  if (i > 30 && (await page.evaluate(() => document.getElementById('toast').style.display === 'block' && document.getElementById('toast').textContent.startsWith('Arrived')))) break;
}
await hold(1.8);
console.log(scene, 'frames', n, (n / FPS).toFixed(1), 's');
await browser.close();
