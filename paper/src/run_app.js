// Runs the real Fog Vision app (../../index.html) in headless Chromium on the photographs in ../photos
// and saves its output for the figures. Nothing here is a measurement.
//   out/<photo>_<setting>.png        final canvas output
//   out/road_east_<buffer>.bin/.json intermediate framebuffers (Dense fog preset), and A.json (tracked airlight)
// Usage: node run_app.js <repoRoot> <photoDir> <outDir>
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const [root, photos, out] = process.argv.slice(2).map((p) => path.resolve(p));
fs.mkdirSync(out, { recursive: true });
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = u.startsWith('/photos/') ? path.join(photos, path.basename(u)) : path.join(root, 'index.html');
  res.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : 'image/jpeg' });
  res.end(fs.readFileSync(f));
});

// Stage settings that build up to the Dense fog preset, one step at a time.
const S = (o) => ({ omega: 0, cgain: 1, flat: 0, expo: 1, gam: 1, nr: 0.4, dn: 0.55, edge: 0, mono: 0, toon: 0, levels: 5, ink: 0.9, abst: 0.55, ...o });
const MAIN = {
  s0_denoise: S({}),
  s1_dehaze: S({ omega: 0.88 }),
  s2_gain: S({ omega: 0.88, cgain: 5 }),
  s3_flatten: S({ omega: 0.88, cgain: 5, flat: 0.55 }),
};
const JOBS = [
  ['road_east', ['light', 'night', 'lane', ...Object.keys(MAIN), 'dense']],
  ...['road_west', 'street_4am', 'approaching_car', 'headlights', 'day_car', 'windscreen'].map((k) => [k, ['light', 'dense']]),
];

(async () => {
  await new Promise((r) => server.listen(8799, r));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const errors = [];
  const run = async ([photo, settings]) => {
    const page = await browser.newPage();
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto('http://localhost:8799/');
    await page.evaluate(async (k) => {
      const im = new Image(); im.src = `/photos/${k}.jpg`; await im.decode(); window.__fog.setSource(im);
    }, photo);
    await page.waitForFunction(() => window.__fog.size[0] > 0);
    const [width, height] = await page.evaluate(() => window.__fog.size);
    await page.setViewportSize({ width, height });
    for (const s of settings) {
      await page.evaluate(([s, p]) => {
        if (p) window.__fog.state.p = { ...p }; else document.querySelector(`[data-preset=${s}]`).click();
        document.getElementById('bar').classList.add('hidden');
      }, [s, MAIN[s]]);
      // the input is a still, so a few frames are enough for a steady state
      const f0 = await page.evaluate(() => window.__fog.frames);
      await page.waitForFunction((f) => window.__fog.frames >= f + 14, f0, { timeout: 90000 });
      await page.waitForTimeout(350);
      await page.locator('#cv').screenshot({ path: path.join(out, `${photo}_${s}.png`) });
    }
    if (photo === 'road_east') {
      for (const b of ['accA', 'mean', 'dev']) {
        const r = await page.evaluate((n) => window.__fog.read(n), b);
        fs.writeFileSync(path.join(out, `road_east_${b}.bin`), Buffer.from(r.data));
        fs.writeFileSync(path.join(out, `road_east_${b}.json`), JSON.stringify({ w: r.w, h: r.h }));
      }
      fs.writeFileSync(path.join(out, 'A.json'), JSON.stringify(await page.evaluate(() => window.__fog.A)));
    }
    await page.close();
    console.log('captured', photo);
  };
  // two photos at a time
  const queue = [...JOBS];
  await Promise.all([0, 1].map(async () => { while (queue.length) await run(queue.shift()); }));
  await browser.close();
  server.close();
  if (errors.length) { console.error('console errors:', errors); process.exit(1); }
  console.log('no console errors');
})();
