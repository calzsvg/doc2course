#!/usr/bin/env node
// Video thumbnails of a lecture series (1280x720 PNG): lecture number, topic and keywords on the left, one drawing on the right.
//   p2v thumbs <series.mjs> [id ...]     writes <id>.png next to the file, and sheet.png with all of them
// series.mjs:
//   export const series = '머신러닝을 위한 수학';
//   export const items = [{ id: '3-1', lecture: '3강', part: '1부', topic: '행렬 분해', keys: ['행렬식', '고유값'], color: 'or',
//     draw: ({ P, C, m }) => { const p = P(90, 430, 120); return p.grid() + p.arr(3, 3, C.ye) + m(300, 90, 'Ax=3x', C.ye, 58); } }];
// draw returns SVG for a 600 x 520 box. Helpers: P(cx, cy, s) = plane with its origin at (cx, cy), s px per unit: grid, axes, arr, line, poly, dot,
// fn (graph), ell (ellipse); m = KaTeX, tx = text, box = rounded rectangle, N = normal density, C = colors. Compute what is drawn; do not eyeball it.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { toolsRequire } from './lib.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..'), req = toolsRequire(ROOT);
const [file, ...pick] = process.argv.slice(2);
if (!file || !fs.existsSync(file)) { console.error('usage: p2v thumbs <series.mjs> [id ...]'); process.exit(2); }
const OUT = path.dirname(path.resolve(file));
const C={w:'#f2f5f8',g:'#8892a0',d:'#3a4452',cy:'#3fd0ff',gr:'#8fd400',or:'#ff9f43',pk:'#ff5c8a',pu:'#b39bff',ye:'#ffd166',te:'#2ee6b8'};
const ORDER = ['cy', 'gr', 'or', 'pk', 'pu', 'ye', 'te'];   // one color per lecture, in turn
const P=(cx,cy,s)=>{const X=x=>+(cx+x*s).toFixed(1),Y=y=>+(cy-y*s).toFixed(1);return{X,Y,
 grid(a=C.d,o=.55){let r='';for(let i=-12;i<=12;i++){const x=cx+i*s,y=cy+i*s;if(x>=0&&x<=600)r+=`<path d="M${x} 0V520"/>`;if(y>=0&&y<=520)r+=`<path d="M0 ${y}H600"/>`}return`<g stroke="${a}" stroke-width="1.5" opacity="${o}">${r}</g>`},
 axes(){return`<g stroke="${C.g}" stroke-width="3"><path d="M0 ${cy}H600"/><path d="M${cx} 0V520"/></g>`},
 arr(x,y,c,x0=0,y0=0,w=10,dash=''){const a=X(x0),b=Y(y0),p=X(x),q=Y(y),l=Math.hypot(p-a,q-b),u=(p-a)/l,v=(q-b)/l,h=w*3;const ex=p-u*h*.8,ey=q-v*h*.8;return`<path d="M${a} ${b}L${ex} ${ey}" stroke="${c}" stroke-width="${w}" stroke-linecap="round" fill="none" ${dash&&`stroke-dasharray="${dash}"`}/><path d="M${p} ${q}L${p-u*h-v*h*.55} ${q-v*h+u*h*.55}L${p-u*h+v*h*.55} ${q-v*h-u*h*.55}Z" fill="${c}"/>`},
 line(p,c,w=6,ex=''){return`<path d="M${p.map(q=>X(q[0])+' '+Y(q[1])).join('L')}" stroke="${c}" stroke-width="${w}" fill="none" stroke-linejoin="round" stroke-linecap="round" ${ex}/>`},
 poly(p,c,o=.25,w=5){return`<path d="M${p.map(q=>X(q[0])+' '+Y(q[1])).join('L')}Z" stroke="${c}" stroke-width="${w}" fill="${c}" fill-opacity="${o}" stroke-linejoin="round"/>`},
 dot(x,y,c,r=13){return`<circle cx="${X(x)}" cy="${Y(y)}" r="${r}" fill="${c}"/>`},
 fn(f,a,b,c,w=9,fill=0){const p=[];for(let i=0;i<=160;i++){const x=a+(b-a)*i/160;p.push([x,f(x)])}return(fill?`<path d="M${X(a)} ${Y(0)}L${p.map(q=>X(q[0])+' '+Y(q[1])).join('L')}L${X(b)} ${Y(0)}Z" fill="${c}" fill-opacity="${fill}"/>`:'')+this.line(p,c,w)},
 ell(M,r,c,w=5,f=0,o=[0,0]){const p=[];for(let i=0;i<=120;i++){const t=i*Math.PI/60,u=r*Math.cos(t),v=r*Math.sin(t);p.push([o[0]+M[0]*u+M[1]*v,o[1]+M[2]*u+M[3]*v])}return this.poly(p,c,f,w)}}};
const tx=(x,y,s,c=C.w,z=44,a='middle')=>`<text x="${x}" y="${y}" fill="${c}" font-size="${z}" font-weight="800" text-anchor="${a}" paint-order="stroke" stroke="#0b0f14" stroke-width="9" stroke-linejoin="round">${s}</text>`;
const m=(x,y,s,c=C.w,z=46,w=300)=>`<foreignObject x="${x-w/2}" y="${y-z}" width="${w}" height="${z*2.4}" style="overflow:visible"><div xmlns="http://www.w3.org/1999/xhtml" class="k" style="color:${c};font-size:${z}px" data-k="${s.replace(/&/g,'&amp;').replace(/"/g,'&quot;')}"></div></foreignObject>`;
const N=(x,u,s)=>Math.exp(-((x-u)**2)/(2*s*s))/(s*Math.sqrt(2*Math.PI));
const box=(x,y,w,h,c,o=1,r=12)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}" fill-opacity="${o}"/>`;

const { series, items } = await import(pathToFileURL(path.resolve(file)).href);
const lectures = [...new Set(items.map(i => i.lecture))], colorOf = i => C[i.color || ORDER[lectures.indexOf(i.lecture) % ORDER.length]] || i.color;
const katexDir = path.dirname(req.resolve('katex/dist/katex.min.css'));
const page = i => { const c = colorOf(i), t = i.topic, [a, b = ''] = i.keys;
return`<!doctype html><meta charset=utf8><link rel=stylesheet href="${pathToFileURL(path.join(katexDir,'katex.min.css'))}"><script src="${pathToFileURL(path.join(katexDir,'katex.min.js'))}"></script><style>*{margin:0;box-sizing:border-box}body{width:1280px;height:720px;overflow:hidden;background:radial-gradient(circle at 78% 42%,${c}2e,transparent 52%),#0b0f14;font-family:"Apple SD Gothic Neo","Noto Sans CJK KR",sans-serif;color:${C.w};position:relative}.bar{position:absolute;left:0;top:0;bottom:0;width:18px;background:${c}}.top{position:absolute;left:62px;top:52px;display:flex;align-items:center;gap:22px}.n{background:${c};color:#0b0f14;font-weight:900;font-size:92px;line-height:1;padding:16px 28px 12px;border-radius:22px;letter-spacing:-3px}.p{border:6px solid ${c};color:${c};font-weight:800;font-size:58px;line-height:1;padding:20px 24px 16px;border-radius:22px}.t{position:absolute;left:60px;top:222px;font-weight:900;font-size:${t.length>6?98:t.length>5?106:t.length>4?116:136}px;letter-spacing:-5px;line-height:1.1;white-space:nowrap}.h{position:absolute;left:64px;top:398px;font-weight:800;font-size:70px;line-height:1.24;letter-spacing:-2.5px;color:${C.ye};white-space:nowrap}.s{position:absolute;left:66px;bottom:42px;font-size:32px;font-weight:700;color:#a9b4c2}svg{position:absolute;left:650px;top:92px;overflow:visible}.k{display:flex;justify-content:center;white-space:nowrap;line-height:1.2}.katex{font-size:1em!important}</style><div class=bar></div><div class=top><div class=n>${i.lecture}</div>${i.part?`<div class=p>${i.part}</div>`:''}</div><div class=t>${t}</div><div class=h>${a}<br>${b}</div><div class=s>${series}</div><svg width=600 height=520 viewBox="0 0 600 520" font-family="Apple SD Gothic Neo">${i.draw(K)}</svg><script>document.querySelectorAll('.k').forEach(e=>katex.render(e.dataset.k,e,{displayMode:false,throwOnError:true}))</script>`};
const K = { P, C, tx, m, N, box };

let chromium;
try { const pw = await import(pathToFileURL(req.resolve('playwright')).href); chromium = pw.chromium || pw.default.chromium; }
catch { console.error('Playwright is not installed. Run ./p2v setup.'); process.exit(3); }
const br = await chromium.launch(), tmp = path.join(OUT, `.thumb-${process.pid}.html`); let bad = 0;
try {
  const pg = await br.newPage({ viewport: { width: 1280, height: 720 } });
  let cur = ''; pg.on('pageerror', e => { bad++; console.log('FAIL', cur, e.message); });
  const show = async html => { fs.writeFileSync(tmp, html); await pg.goto(pathToFileURL(tmp).href); await pg.evaluate(() => document.fonts.ready); };
  for (const i of items.filter(i => !pick.length || pick.includes(i.id))) {
    cur = i.id; await show(page(i));
    const over = await pg.evaluate(() => {
      const r = [...document.querySelectorAll('.t,.h')].filter(e => e.getBoundingClientRect().right > 690).map(e => e.textContent);
      const k = [...document.querySelectorAll('.k')].filter(e => { const b = (e.querySelector('.katex') || e).getBoundingClientRect(); return b.right > 1275 || b.left < 640 || b.bottom > 715 || b.top < 0; }).map(e => e.dataset.k);
      return [...r, ...k]; });
    if (over.length) { bad++; console.log('FAIL', i.id, 'does not fit:', over.join(' / ')); }
    await pg.screenshot({ path: path.join(OUT, `${i.id}.png`) });
  }
  const all = items.filter(i => fs.existsSync(path.join(OUT, `${i.id}.png`)));
  await pg.setViewportSize({ width: 1970, height: Math.ceil(all.length / 4) * 280 + 10 });
  await show(`<body style="margin:5px;background:#222;display:grid;grid-template-columns:repeat(4,480px);gap:10px">${all.map(i => `<img src="${i.id}.png" width=480>`).join('')}`);
  await pg.screenshot({ path: path.join(OUT, 'sheet.png') });
  console.log(`${all.length} thumbnails, ${bad} problem(s) -> ${path.join(OUT, 'sheet.png')}`);
} finally { await br.close(); fs.rmSync(tmp, { force: true }); }
process.exit(bad ? 1 : 0);
