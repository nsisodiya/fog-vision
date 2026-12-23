// Compiles src/paper.html into the PDF: renders KaTeX math server-side, fills in figure paths,
// result tables (from build/eval/results.json) and run metadata, then prints with headless Chromium.
// Usage: node build_pdf.js <paperDir> <outPdf>
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const katex = require(path.resolve(process.argv[2], 'node_modules/katex'));
const { chromium } = require('playwright');

const P = path.resolve(process.argv[2]);
const OUT = path.resolve(process.argv[3]);
const B = path.join(P, 'build');
const R = JSON.parse(fs.readFileSync(path.join(B, 'eval/results.json'), 'utf8'));
const app = (l, p) => JSON.parse(fs.readFileSync(path.join(B, `app/${l}_${p}.json`), 'utf8'));
const nm = (m) => 'file://' + path.join(P, 'node_modules', m);

let html = fs.readFileSync(path.join(P, 'src/paper.html'), 'utf8');

// ---------- math ----------
const ent = (t) => t.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').replace(/&nbsp;/g, ' ');
html = html.replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => katex.renderToString(ent(tex.trim()), { displayMode: true, throwOnError: true, strict: false }));
html = html.replace(/(^|[^\\$])\$([^$\n]+?)\$/g, (_, pre, tex) => pre + katex.renderToString(ent(tex), { throwOnError: true, strict: false }));
html = html.replace(/\\\$/g, '$');

// ---------- tables ----------
const ORDER = ['Input (1 frame)', 'Input (temporal)', 'HE', 'CLAHE', 'DCP', 'FV Light', 'FV Dense', 'FV Lane', 'FV Night', 'FV Cartoon', 'Fog-free reference'];
const LABEL = {
  'Input (1 frame)': 'Input, single frame', 'Input (temporal)': 'Input, temporal EMA', HE: 'Global HE', CLAHE: 'CLAHE [17]',
  DCP: 'Dark channel prior [4]', 'FV Light': 'Fog Vision · Light fog', 'FV Dense': 'Fog Vision · Dense fog', 'FV Lane': 'Fog Vision · Lane assist',
  'FV Night': 'Fog Vision · Night boost', 'FV Cartoon': 'Fog Vision · Cartoon', 'Fog-free reference': 'Fog-free reference',
};
const COLS = [
  ['lane_cnr_near', 'Lane CNR<br>5–15 m', 1, 2], ['lane_cnr_mid', 'Lane CNR<br>15–35 m', 1, 2], ['ped_cnr', 'Ped. CNR<br>22 m', 1, 2],
  ['car_cnr', 'Car CNR<br>34 m', 1, 2], ['noise_road', 'Noise σ<br>road', -1, 4], ['noise_sky', 'Noise σ<br>sky', -1, 4],
  ['edge_p', 'Edge<br>P', 1, 2], ['edge_r', 'Edge<br>R', 1, 2], ['edge_f1', 'Edge<br>F1', 1, 3],
];
function table(level) {
  const rows = ORDER.filter((m) => R[level][m]);
  const cand = rows.filter((m) => m !== 'Fog-free reference' && m !== 'Input (1 frame)');
  const best = {};
  for (const [k, , dir] of COLS) {
    best[k] = cand.reduce((a, m) => ((dir > 0 ? R[level][m][k] > R[level][a][k] : R[level][m][k] < R[level][a][k]) ? m : a), cand[0]);
  }
  let t = '<table class="res"><thead><tr><th>Method</th>' + COLS.map((c) => `<th>${c[1]}</th>`).join('') + '</tr></thead><tbody>';
  for (const m of rows) {
    const cls = m.startsWith('FV') ? ' class="fv"' : m === 'Fog-free reference' ? ' class="ref"' : '';
    t += `<tr${cls}><td>${LABEL[m]}</td>` + COLS.map(([k, , , d]) => {
      const v = R[level][m][k].toFixed(d);
      return `<td>${best[k] === m ? `<b>${v}</b>` : v}</td>`;
    }).join('') + '</tr>';
  }
  return t + '</tbody></table>';
}
for (const l of ['light', 'medium', 'dense']) html = html.replace(`{{table:${l}}}`, table(l));

// ---------- cost model (texture fetches per frame at the 1280x720 processing cap) ----------
const W = 1280, H = 720, SW = 160, SH = 90, HW = 640, HH = 360, full = W * H, small = SW * SH, half = HW * HH;
const COST = [
  ['Frame upload (texImage2D, FLIP_Y)', '—', '—', 0, 'one upload of the camera frame (up to 1920×1080)'],
  ['Temporal EMA', '1', '1280×720', 2 * full, '2 per pixel'],
  ['Downsample 1: dark channel + mean', '1/8', '160×90', 16 * small, '16 bilinear = 64 texels'],
  ['Gaussian blur of (D̄, μ), H+V ×2', '1/8', '160×90', 20 * small, '4 passes × 5'],
  ['Downsample 2: mean abs. deviation', '1/8', '160×90', 32 * small, '16 frame + 16 mean'],
  ['Gaussian blur of σ, H+V ×2', '1/8', '160×90', 20 * small, '4 passes × 5'],
  ['Airlight read-back (every 6th frame)', '1/8', '160×90', 0, '57.6 KB readPixels'],
  ['Final shader (dn > 0)', '1', '1280×720', 11 * full, '1 + 8 neighbours + μ + σ'],
  ['+ lane Sobel (Lane assist only)', '1', '1280×720', 8 * full, '8 taps'],
  ['Cartoon: copy to ½ res', '1/2', '640×360', 1 * half, ''],
  ['Cartoon: structure tensor + blur', '1/2', '640×360', 18 * half, '8 Sobel + 2×5 blur'],
  ['Cartoon: flow bilateral, 3 iter. × 2 passes', '1/2', '640×360', 72 * half, '6 × (1 tensor + 11)'],
  ['Cartoon: DoG + ridge', '1/2', '640×360', 17 * half, '1 + 11 + 5'],
  ['Cartoon: line integral (LIC)', '1/2', '640×360', 34 * half, '2 + 2 × 8 × 2'],
  ['Cartoon: composite to screen', '1', '1280×720', 2 * full, 'base + edge'],
];
const M = (x) => (x / 1e6).toFixed(2);
let cost = '<table class="cost"><thead><tr><th>Pass</th><th>Scale</th><th>Target</th><th>Fetches / frame (M)</th><th>Notes</th></tr></thead><tbody>';
for (const [n, s, t, f, note] of COST) cost += `<tr><td>${n}</td><td>${s}</td><td>${t}</td><td>${f ? M(f) : '—'}</td><td>${note}</td></tr>`;
const base = COST.slice(1, 8).reduce((a, r) => a + r[3], 0);
const lane = base + COST[8][3];
const toon = base + COST.slice(9).reduce((a, r) => a + r[3], 0);
cost += `<tr class="sum"><td>Total: Light / Dense / Night</td><td></td><td></td><td>${M(base)}</td><td></td></tr>`;
cost += `<tr class="sum"><td>Total: Lane assist</td><td></td><td></td><td>${M(lane)}</td><td>${(lane / base).toFixed(2)}× Dense</td></tr>`;
cost += `<tr class="sum"><td>Total: Cartoon</td><td></td><td></td><td>${M(toon)}</td><td>${(toon / base).toFixed(2)}× Dense</td></tr>`;
cost += '</tbody></table>';
html = html.replace('{{table:cost}}', cost);

// ---------- scalar placeholders ----------
const fps = {};
for (const l of ['light', 'medium', 'dense']) for (const p of ['off', 'light', 'dense', 'lane', 'night', 'toon']) fps[`${l}_${p}`] = app(l, p).fps;
const avg = (p) => (['light', 'medium', 'dense'].reduce((a, l) => a + fps[`${l}_${p}`], 0) / 3);
const val = {
  'fps:off': avg('off').toFixed(1), 'fps:light': avg('light').toFixed(1), 'fps:dense': avg('dense').toFixed(1),
  'fps:lane': avg('lane').toFixed(1), 'fps:night': avg('night').toFixed(1), 'fps:toon': avg('toon').toFixed(1),
  'ratio:lane': (avg('dense') / avg('lane')).toFixed(2), 'ratio:toon': (avg('dense') / avg('toon')).toFixed(2),
  'model:lane': (lane / base).toFixed(2), 'model:toon': (toon / base).toFixed(2),
  'A:light': R.light._A.toFixed(3), 'A:medium': R.medium._A.toFixed(3), 'A:dense': R.dense._A.toFixed(3),
  'dcp:s': R._dcp_seconds.toFixed(2), 'clahe:ms': (R._clahe_seconds * 1000).toFixed(0),
  commit: execSync('git rev-parse --short HEAD', { cwd: P }).toString().trim(),
  date: new Date().toISOString().slice(0, 10),
};
const r = (l, m, k, d = 2) => R[l][m][k].toFixed(d);
for (const l of ['light', 'medium', 'dense']) {
  for (const [m, key] of [['Input (1 frame)', 'in1'], ['Input (temporal)', 'inT'], ['DCP', 'dcp'], ['CLAHE', 'clahe'], ['FV Light', 'fvl'], ['FV Dense', 'fvd'], ['FV Lane', 'fvlane'], ['FV Night', 'fvn'], ['FV Cartoon', 'fvc'], ['Fog-free reference', 'ref']]) {
    for (const k of Object.keys(R[l][m])) val[`${l}:${key}:${k}`] = r(l, m, k, k.startsWith('noise') ? 4 : 2);
  }
  val[`${l}:noiseRatio`] = (R[l]['Input (temporal)'].noise_road / R[l]['Input (1 frame)'].noise_road).toFixed(2);
  val[`${l}:amp:fvd`] = (R[l]['FV Dense'].noise_road / R[l]['Input (temporal)'].noise_road).toFixed(1);
  val[`${l}:amp:fvlane`] = (R[l]['FV Lane'].noise_road / R[l]['Input (temporal)'].noise_road).toFixed(1);
}
// Figures are embedded as high-quality JPEG (much smaller PDFs than 220-dpi PNG).
fs.mkdirSync(path.join(B, 'figjpg'), { recursive: true });
html = html.replace(/\{\{fig:([a-z_]+)\}\}/g, (_, f) => {
  const src = path.join(B, 'fig', f + '.png'), dst = path.join(B, 'figjpg', f + '.jpg');
  execSync(`python3 -c "from PIL import Image; Image.open('${src}').convert('RGB').save('${dst}', quality=90, optimize=True, subsampling=0)"`);
  return 'file://' + dst;
});
html = html.replace(/\{\{([a-zA-Z]+:[a-zA-Z0-9:_]+|commit|date)\}\}/g, (s, k) => {
  if (!(k in val)) throw new Error('unknown placeholder ' + k);
  return val[k];
});
html = html.replace('{{css}}', [
  nm('katex/dist/katex.min.css'), nm('@fontsource/source-serif-4/400.css'), nm('@fontsource/source-serif-4/400-italic.css'),
  nm('@fontsource/source-serif-4/600.css'), nm('@fontsource/source-serif-4/700.css'), nm('@fontsource/source-sans-3/400.css'),
  nm('@fontsource/source-sans-3/600.css'), nm('@fontsource/source-sans-3/700.css'), nm('@fontsource/jetbrains-mono/400.css'),
].map((h) => `<link rel="stylesheet" href="${h}">`).join('\n'));
if (/\{\{/.test(html)) throw new Error('unfilled placeholder: ' + html.match(/\{\{[^}]*\}\}/)[0]);

const rendered = path.join(B, 'paper.rendered.html');
fs.writeFileSync(rendered, html);

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto('file://' + rendered, { waitUntil: 'networkidle' });
  await page.evaluate(() => document.fonts.ready);
  await page.pdf({
    path: OUT, format: 'A4', printBackground: true,
    margin: { top: '20mm', bottom: '20mm', left: '19mm', right: '19mm' },
    displayHeaderFooter: true,
    headerTemplate: '<div style="width:100%;font-size:7.5px;color:#888;padding:0 19mm;font-family:sans-serif;display:flex;justify-content:space-between"><span>Fog Vision: real-time client-side visibility enhancement for night fog</span><span>Technical report</span></div>',
    footerTemplate: '<div style="width:100%;font-size:8px;color:#888;text-align:center;font-family:sans-serif"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
  });
  await browser.close();
  console.log('wrote', OUT);
})();
