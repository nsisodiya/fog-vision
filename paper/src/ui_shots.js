// Phone-sized screenshots of the real app UI for the paper. Usage: node ui_shots.js <repoRoot> <photoDir> <figDir>
const http = require('http');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

const [root, photos, fig] = process.argv.slice(2).map((p) => path.resolve(p));
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split('?')[0]);
  const f = path.join(root, u === '/' ? 'index.html' : u);
  fs.readFile(f, (e, d) => { if (e) { res.writeHead(404); res.end(); } else { res.writeHead(200); res.end(d); } });
});

(async () => {
  await new Promise((r) => server.listen(8798, r));
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  // portrait start screen
  let p = await b.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  await p.goto('http://localhost:8798/');
  await p.waitForTimeout(400);
  await p.screenshot({ path: path.join(fig, 'ui_start.png') });
  await p.close();
  // landscape running app
  p = await b.newPage({ viewport: { width: 844, height: 390 }, deviceScaleFactor: 2 });
  await p.goto('http://localhost:8798/');
  const [fc] = await Promise.all([p.waitForEvent('filechooser'), p.click('#bTest')]);
  await fc.setFiles(path.join(photos, 'road_east.jpg'));
  await p.click('[data-preset=dense]');
  await p.waitForTimeout(2500);
  await p.screenshot({ path: path.join(fig, 'ui_dense.png') });
  await p.click('#bCompare');
  await p.evaluate(() => { window.__fog.state.split = 0.5; });
  await p.waitForTimeout(1500);
  await p.screenshot({ path: path.join(fig, 'ui_compare.png') });
  await p.click('#bCompare');
  await p.click('#bTune');
  await p.waitForTimeout(1200);
  await p.screenshot({ path: path.join(fig, 'ui_tune.png') });
  await b.close();
  server.close();
  console.log('ui shots done');
})();
