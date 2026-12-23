// Runs the real Fog Vision app (../../index.html) in headless Chromium on the rendered illustration
// scene and captures the images used in the report. Nothing here is a measurement: it only records
// what the pipeline outputs, stage by stage, so the figures show the actual code at work.
//
// For each fog level it plays the 12 noise realisations as a static-camera "video" (so the temporal
// filter behaves as it would on a live camera) and saves:
//   out/<level>_<name>.png                 final canvas output (1280x720) for presets and stage settings
//   out/buf_<level>_<name>_<buffer>.bin/.json   raw RGBA8 intermediate framebuffers (selected runs)
//   out/<level>_<name>.json                {A} the airlight value the tracker used for that capture
// Usage: node run_app.js <repoRoot> <sceneDir> <outDir>
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const [root, scene, out] = process.argv.slice(2).map((p) => path.resolve(p));
fs.mkdirSync(out, { recursive: true });

const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = u.startsWith('/scene/') ? path.join(scene, u.slice(7)) : path.join(root, u === '/' ? 'index.html' : u);
  fs.readFile(f, (err, data) => {
    if (err) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : 'image/png' });
    res.end(data);
  });
});

// Dense-fog preset values, and the cumulative "stage" settings that build up to it.
const DENSE = { omega: .88, cgain: 5, flat: .55, expo: 1.25, gam: .85, nr: .40, dn: .55, edge: 0, mono: 0, toon: 0, levels: 5, ink: .9, abst: .55 };
const NONE = { omega: 0, cgain: 1, flat: 0, expo: 1, gam: 1, nr: 0, dn: 0, edge: 0, mono: 0, toon: 0, levels: 5, ink: .9, abst: .55 };
const STAGES = [
  ['s1_temporal', { ...NONE, nr: DENSE.nr }],
  ['s2_spatial', { ...NONE, nr: DENSE.nr, dn: DENSE.dn }],
  ['s3_dehaze', { ...NONE, nr: DENSE.nr, dn: DENSE.dn, omega: DENSE.omega }],
  ['s4_gain', { ...NONE, nr: DENSE.nr, dn: DENSE.dn, omega: DENSE.omega, cgain: DENSE.cgain }],
  ['s5_flatten', { ...NONE, nr: DENSE.nr, dn: DENSE.dn, omega: DENSE.omega, cgain: DENSE.cgain, flat: DENSE.flat }],
  ['s6_tone', { ...DENSE }],
  ['g_only', { ...NONE, nr: DENSE.nr, dn: DENSE.dn, cgain: DENSE.cgain }],   // contrast gain without dehaze
];
const PRESETS = ['off', 'light', 'dense', 'lane', 'night'];
const RUNS = {
  medium: [...PRESETS.map((p) => ['preset', p]), ...STAGES.map((s) => ['stage', ...s])],
  dense: PRESETS.map((p) => ['preset', p]),
};
const DUMP = { medium: { dense: ['accA', 'mean', 'dev'] } };

(async () => {
  await new Promise((r) => server.listen(8799, r));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const errors = [];
  for (const [level, runs] of Object.entries(RUNS)) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto('http://localhost:8799/');
    await page.evaluate(async (level) => {
      const imgs = await Promise.all([...Array(12).keys()].map((k) => new Promise((res) => {
        const im = new Image(); im.onload = () => res(im);
        im.src = `/scene/fog_${level}_${String(k).padStart(2, '0')}.png`;
      })));
      const c = document.createElement('canvas'); c.width = 1280; c.height = 720;
      const ctx = c.getContext('2d');
      let i = 0;
      const tick = () => { ctx.drawImage(imgs[i++ % 12], 0, 0); requestAnimationFrame(tick); };
      tick();
      window.__fog.setSource(c);
    }, level);
    for (const [kind, name, params] of runs) {
      if (kind === 'preset') {
        await page.evaluate(() => document.getElementById('bar').classList.remove('hidden'));
        await page.click(`[data-preset=${name}]`);
      } else {
        await page.evaluate((p) => { window.__fog.state.p = Object.assign({}, p); }, params);
      }
      await page.evaluate(() => document.getElementById('bar').classList.add('hidden'));
      // let the temporal filter and the airlight tracker settle
      const f0 = await page.evaluate(() => window.__fog.frames);
      await page.waitForFunction((f0) => window.__fog.frames >= f0 + 36, f0, { timeout: 120000 });
      await page.waitForTimeout(300);
      await page.locator('#cv').screenshot({ path: path.join(out, `${level}_${name}.png`) });
      fs.writeFileSync(path.join(out, `${level}_${name}.json`), JSON.stringify({ A: await page.evaluate(() => window.__fog.A) }));
      for (const b of (DUMP[level] && DUMP[level][name]) || []) {
        const r = await page.evaluate((b) => window.__fog.read(b), b);
        fs.writeFileSync(path.join(out, `buf_${level}_${name}_${b}.bin`), Buffer.from(r.data));
        fs.writeFileSync(path.join(out, `buf_${level}_${name}_${b}.json`), JSON.stringify({ w: r.w, h: r.h }));
      }
      console.log('captured', level, name);
    }
    await page.close();
  }
  await browser.close();
  server.close();
  if (errors.length) { console.error('console errors:', errors); process.exit(1); }
  console.log('no console errors');
})();
