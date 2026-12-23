// Runs the real Fog Vision app (../../index.html) in headless Chromium on the synthetic benchmark.
// For each fog level it plays the 12 noise realisations as a static-camera "video" through the
// GPU pipeline, switches through every preset, and saves:
//   out/<level>_<preset>.png      final output (canvas, native 1280x720)
//   out/<level>_<preset>.json     {A, fps, frames}
//   out/buf_<level>_<preset>_<buffer>.bin + .json   raw RGBA8 intermediate buffers (selected runs)
// Usage: node run_app.js <repoRoot> <benchDir> <outDir>
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const [root, bench, out] = process.argv.slice(2).map((p) => path.resolve(p));
fs.mkdirSync(out, { recursive: true });

const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = u.startsWith('/bench/') ? path.join(bench, u.slice(7)) : path.join(root, u === '/' ? 'index.html' : u);
  fs.readFile(f, (err, data) => {
    if (err) { res.writeHead(404); res.end(); return; }
    res.writeHead(200, { 'Content-Type': f.endsWith('.html') ? 'text/html' : 'image/png' });
    res.end(data);
  });
});

const LEVELS = ['light', 'medium', 'dense'];
const PRESETS = ['off', 'light', 'dense', 'lane', 'night', 'toon'];
const DUMP = {
  dense: { dense: ['accA', 'mean', 'dev'], toon: ['enh', 'hA', 'st', 'e1', 'e2'] },
};

(async () => {
  await new Promise((r) => server.listen(8799, r));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const errors = [];
  for (const level of LEVELS) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 });
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('pageerror', (e) => errors.push(e.message));
    await page.goto('http://localhost:8799/');
    // Play the 12 noise realisations, one per rendered frame, via a canvas source.
    await page.evaluate(async (level) => {
      const imgs = await Promise.all([...Array(12).keys()].map((k) => new Promise((res) => {
        const im = new Image(); im.onload = () => res(im);
        im.src = `/bench/fog_${level}_${String(k).padStart(2, '0')}.png`;
      })));
      const c = document.createElement('canvas'); c.width = 1280; c.height = 720;
      const ctx = c.getContext('2d');
      let i = 0;
      const tick = () => { ctx.drawImage(imgs[i++ % 12], 0, 0); requestAnimationFrame(tick); };
      tick();
      window.__fog.setSource(c);
    }, level);
    for (const preset of PRESETS) {
      await page.evaluate(() => { document.getElementById('bar').classList.remove('hidden'); });
      await page.click(`[data-preset=${preset}]`);
      await page.evaluate(() => { document.getElementById('bar').classList.add('hidden'); });
      // let the temporal filter and airlight estimate settle: >= 36 frames after the switch
      const f0 = await page.evaluate(() => window.__fog.frames);
      const t0 = Date.now();
      await page.waitForFunction((f0) => window.__fog.frames >= f0 + 36, f0, { timeout: 120000 });
      const dt = (Date.now() - t0) / 1000;
      const fps = 36 / dt;
      await page.waitForTimeout(300);
      await page.locator('#cv').screenshot({ path: path.join(out, `${level}_${preset}.png`) });
      const A = await page.evaluate(() => window.__fog.A);
      fs.writeFileSync(path.join(out, `${level}_${preset}.json`), JSON.stringify({ A, fps }));
      for (const b of (DUMP[level] && DUMP[level][preset]) || []) {
        const r = await page.evaluate((b) => window.__fog.read(b), b);
        fs.writeFileSync(path.join(out, `buf_${level}_${preset}_${b}.bin`), Buffer.from(r.data));
        fs.writeFileSync(path.join(out, `buf_${level}_${preset}_${b}.json`), JSON.stringify({ w: r.w, h: r.h }));
      }
      console.log(level, preset, 'A=', A.toFixed(3), 'fps(swiftshader)=', fps.toFixed(1));
    }
    await page.close();
  }
  await browser.close();
  server.close();
  fs.writeFileSync(path.join(out, 'errors.json'), JSON.stringify(errors));
  console.log('console errors:', errors.length);
})();
