// Compiles src/paper.html into the PDF: renders KaTeX math server-side, fills in figure paths,
// the texture-fetch table (counted from the shaders) and revision, then prints with headless Chromium.
// Usage: node build_pdf.js <paperDir> <outPdf>
const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');
const katex = require(path.resolve(process.argv[2], 'node_modules/katex'));
const { chromium } = require('playwright');

const P = path.resolve(process.argv[2]);
const OUT = path.resolve(process.argv[3]);
const B = path.join(P, 'build');
const nm = (m) => 'file://' + path.join(P, 'node_modules', m);

let html = fs.readFileSync(path.join(P, 'src/paper.html'), 'utf8');

// ---------- math ----------
const ent = (t) => t.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').replace(/&nbsp;/g, ' ');
html = html.replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => katex.renderToString(ent(tex.trim()), { displayMode: true, throwOnError: true, strict: false }));
html = html.replace(/(^|[^\\$])\$([^$\n]+?)\$/g, (_, pre, tex) => pre + katex.renderToString(ent(tex), { throwOnError: true, strict: false }));
html = html.replace(/\\\$/g, '$');

// ---------- cost model (texture fetches per frame at the 1280x720 processing cap) ----------
const W = 1280, H = 720, SW = 160, SH = 90, full = W * H, small = SW * SH;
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
];
const M = (x) => (x / 1e6).toFixed(2);
let cost = '<table class="cost"><thead><tr><th>Pass</th><th>Scale</th><th>Target</th><th>Fetches / frame (M)</th><th>Notes</th></tr></thead><tbody>';
for (const [n, s, t, f, note] of COST) cost += `<tr><td>${n}</td><td>${s}</td><td>${t}</td><td>${f ? M(f) : '—'}</td><td>${note}</td></tr>`;
const base = COST.slice(1, 8).reduce((a, r) => a + r[3], 0);
const lane = base + COST[8][3];
cost += `<tr class="sum"><td>Total: Light, Dense, Night</td><td></td><td></td><td>${M(base)}</td><td></td></tr>`;
cost += `<tr class="sum"><td>Total: Lane assist</td><td></td><td></td><td>${M(lane)}</td><td>${(lane / base).toFixed(2)}× Dense</td></tr>`;
cost += '</tbody></table>';
html = html.replace('{{table:cost}}', cost);

// ---------- scalar placeholders ----------
const val = {
  commit: execSync('git rev-parse --short HEAD', { cwd: P }).toString().trim(),
  date: new Date().toISOString().slice(0, 10),
};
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
    headerTemplate: '<div style="width:100%;font-size:7.5px;color:#888;padding:0 19mm;font-family:sans-serif;display:flex;justify-content:space-between"><span>Fog Vision: system description and algorithm</span><span>Technical report</span></div>',
    footerTemplate: '<div style="width:100%;font-size:8px;color:#888;text-align:center;font-family:sans-serif"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
  });
  await browser.close();
  console.log('wrote', OUT);
})();
