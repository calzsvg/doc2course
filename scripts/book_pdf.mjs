#!/usr/bin/env node
// Prints the textbook: formulas (KaTeX) -> one self-contained HTML -> layout audit -> A4 PDF with bookmarks. Called by scripts/book.py.
//   node scripts/book_pdf.mjs <in.html> <out.html> <out.pdf> <layout.json>
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { toolsRequire } from './lib.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [inHtml, outHtml, outPdf, layoutFile] = process.argv.slice(2);
if (!layoutFile) { console.error('usage: node scripts/book_pdf.mjs in.html out.html out.pdf layout.json'); process.exit(2); }
const req = toolsRequire(ROOT), problems = [];
let html = fs.readFileSync(inHtml, 'utf8');
const un = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#x27;/g, "'").replace(/&amp;/g, '&');

if (html.includes('class="m"')) {
  let katex;
  try { katex = req('katex'); } catch { console.error('KaTeX is not installed. Run ./p2v setup once more.'); process.exit(3); }
  html = html.replace(/<(span|div) class="m" data-d="([01])" data-tex="([^"]*)"><\/\1>/g, (_, tag, d, t) => {
    const tex = un(t);
    try { return `<${tag} class="m">${katex.renderToString(tex, { displayMode: d === '1', throwOnError: true, strict: 'ignore', output: 'html' })}</${tag}>`; }
    catch (e) { problems.push(['FAIL', 'formula', `${String(e.message).split('\n')[0].slice(0, 160)}: ${tex.slice(0, 80)}`]); return `<b class="bad">${t}</b>`; }
  });
  const dir = path.dirname(req.resolve('katex/dist/katex.min.css'));
  const css = fs.readFileSync(path.join(dir, 'katex.min.css'), 'utf8')
    .replace(/src:([^;}]*)/g, (all, list) => { const m = list.match(/url\((fonts\/[^)]+\.woff2)\)/); return m ? `src:url(data:font/woff2;base64,${fs.readFileSync(path.join(dir, m[1])).toString('base64')}) format("woff2")` : all; });
  html = html.replace('<!--KATEX-->', () => `<style>${css}</style>`);
}
fs.writeFileSync(outHtml, html);

let chromium;
try { const pw = await import(pathToFileURL(req.resolve('playwright')).href); chromium = pw.chromium || pw.default.chromium; }
catch { console.error(`Playwright is not installed (./p2v setup). Open ${outHtml} in a browser and print it to PDF instead.`); process.exit(3); }
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ viewport: { width: 794, height: 1123 } });
  await page.route('**/*', r => /^(file|data|about):/.test(r.request().url()) ? r.continue() : r.abort());   // the book needs nothing from the network
  await page.emulateMedia({ media: 'print' });
  await page.goto(pathToFileURL(path.resolve(outHtml)).href);
  await page.evaluate(() => document.fonts.ready);
  // A particle or closing mark right after a formula stays on its line ("$S$의" must not break into "S / 의"): it moves into the formula's last piece.
  await page.evaluate(() => {
    for (const m of document.querySelectorAll('span.m')) {
      const t = m.nextSibling, base = [...m.querySelectorAll('.katex-html > .base')].pop();
      const run = t && t.nodeType === 3 && base ? t.data.match(/^[)\]},.;:!?%”’]*[가-힣]*[)\]},.;:!?%”’]*/)[0] : '';
      if (!run) continue;
      const s = document.createElement('span'); s.className = 'tail'; s.textContent = run; base.append(s); t.data = t.data.slice(run.length);
    }
    // A short formula stays on one line ("5 × 2" must not break after "×"); a long one may still break at its operators.
    for (const m of document.querySelectorAll('span.m')) {
      const k = m.querySelector('.katex-html'), host = m.closest('td, li, p, .box') || m.parentElement;
      if (k && [...k.querySelectorAll(':scope > .base')].reduce((w, b) => w + b.getBoundingClientRect().width, 0) < .6 * host.getBoundingClientRect().width) k.style.whiteSpace = 'nowrap';
    }
  });
  problems.push(...await page.evaluate(() => {
    const out = [], main = document.querySelector('main').getBoundingClientRect(), where = el => (el.closest('[data-src]') || {}).dataset?.src || '?';
    const say = (st, el, t) => out.push([st, where(el), t]);
    const px = v => Math.round(v) + ' px';
    for (const el of document.querySelectorAll('.ch table, .ch pre, .ch p, .ch li, .ch h1, .ch h2, .ch h3, .ch .box, .ch figure svg, .ch figure img')) {
      const r = el.getBoundingClientRect(), over = Math.max(r.right - main.right, main.left - r.left);
      if (over > 1.5) say('FAIL', el, `<${el.tagName.toLowerCase()}> sticks out of the page by ${px(over)}: make it narrower`);
      const box = el.closest('td, .box');
      if (box && box !== el && r.right - box.getBoundingClientRect().right > 1.5) say('FAIL', el, `<${el.tagName.toLowerCase()}> sticks out of its box by ${px(r.right - box.getBoundingClientRect().right)}`);
      if (el.tagName === 'PRE' && el.scrollWidth > el.clientWidth + 1) say('FAIL', el, `code line is ${px(el.scrollWidth - el.clientWidth)} too long: break it`);
    }
    for (const el of document.querySelectorAll('.ch .m')) {
      const host = el.closest('.eq, td, li, p, .box, h2, h3') || el, k = el.querySelector('.katex-html') || el, w = Math.max(...[...k.querySelectorAll('.base')].map(b => b.getBoundingClientRect().right), 0);
      const lim = host.getBoundingClientRect().right - (host.querySelector(':scope > .eqn')?.getBoundingClientRect().width || 0);
      if (w - lim > 1.5) say('FAIL', el, `formula is ${px(w - lim)} too wide: split it over lines (aligned)`);
    }
    for (const svg of document.querySelectorAll('figure svg')) {
      const s = svg.getBoundingClientRect(), ts = [...svg.querySelectorAll('text')].filter(t => t.textContent.trim()).map(t => [t, t.getBoundingClientRect()]);
      const vb = svg.viewBox.baseVal, k = vb && vb.width ? s.width / vb.width : 1;
      for (const [t, r] of ts) {
        if (r.left < s.left - 1 || r.right > s.right + 1 || r.top < s.top - 1 || r.bottom > s.bottom + 1) say('FAIL', svg, `figure text is cut off: "${t.textContent.slice(0, 40)}"`);
        const f = parseFloat(getComputedStyle(t).fontSize) * k; if (f < 9.5) say('WARN', svg, `figure text is only ${f.toFixed(1)} px on the page: "${t.textContent.slice(0, 40)}"`);
      }
      ts.forEach(([a, p], i) => ts.slice(i + 1).forEach(([b, q]) => {
        const w = Math.min(p.right, q.right) - Math.max(p.left, q.left), h = Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top);
        if (w > 2 && h > 0 && w * h > .22 * Math.min(p.width * p.height, q.width * q.height)) say('WARN', svg, `figure texts overlap: "${a.textContent.slice(0, 24)}" and "${b.textContent.slice(0, 24)}"`);
      }));
    }
    return out;
  }));
  await page.pdf({ path: outPdf, preferCSSPageSize: true, printBackground: true, outline: true, tagged: true });
} finally { await browser.close(); }
fs.writeFileSync(layoutFile, JSON.stringify({ problems }, null, 1));
