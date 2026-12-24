#!/usr/bin/env node
// Prints a web page to an A4 PDF, so it can be a source like any other document. Called by scripts/topic.py.
//   node scripts/web_pdf.mjs <http(s) url> <out.pdf>      prints {"title": ...}
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { toolsRequire } from './lib.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [url, out] = process.argv.slice(2);
if (!out || !/^https?:\/\//i.test(url)) { console.error('usage: node scripts/web_pdf.mjs <http(s) url> out.pdf'); process.exit(2); }
let chromium;
try { const pw = await import(pathToFileURL(toolsRequire(ROOT).resolve('playwright')).href); chromium = pw.chromium || pw.default.chromium; }
catch { console.error('Playwright is not installed (./p2v setup)'); process.exit(3); }
const browser = await chromium.launch({ headless: true });
let err = '';
try {
  const page = await browser.newPage({ viewport: { width: 1000, height: 1300 } });
  const res = await page.goto(url, { waitUntil: 'load', timeout: 60000 });
  await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {});      // formulas (MathJax) are set after the load
  // Pictures that load on scrolling, and folded sections, would be missing in print.
  await page.evaluate(async () => {
    document.querySelectorAll('details').forEach(d => { d.open = true; });
    document.querySelectorAll('img[loading=lazy]').forEach(i => { i.loading = 'eager'; });
    await Promise.race([Promise.all([...document.images].map(i => i.decode().catch(() => {}))), new Promise(r => setTimeout(r, 8000))]);
  });
  const text = await page.evaluate(() => document.body.innerText.trim().length);
  if (res && !res.ok()) err = `HTTP ${res.status()}`;
  else if (text < 200) err = `the page shows almost no text (${text} characters): it may need a login or block automated reading`;
  else {
    await page.pdf({ path: out, format: 'A4', margin: { top: '14mm', bottom: '14mm', left: '12mm', right: '12mm' }, printBackground: false });
    console.log(JSON.stringify({ title: (await page.title()).trim() }));
  }
} catch (e) { err = String(e.message).split('\n')[0]; }
finally { await browser.close(); }
if (err) { console.error(err); process.exit(1); }
