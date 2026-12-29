// The live feed's page (_layouts/live.html, assets/js/live.js) in a real browser: node live.mjs [site].
// First visit: everything open, and the mark is set only at the end. A return: what moved since is open,
// the rest closed below one line. Nothing new, a broken mark, a link to a closed entry, no script. Each
// check must also fail on its own deliberate break (FAULTS=0 skips that part).
import { chromium, webkit } from 'playwright';
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';

const SITE = path.resolve(process.argv[2] || '/tmp/fp-build/src/_site');
const TYPES = { html: 'text/html', css: 'text/css', js: 'text/javascript', woff2: 'font/woff2' };
let swap = null;                                   // { file, from, to }: one file served changed
const server = http.createServer((q, r) => {
  let p = decodeURIComponent(q.url.split('?')[0]).replace('/claude-routines', '');
  if (p.endsWith('/')) p += 'index.html';
  const file = path.join(SITE, p);
  if (!file.startsWith(SITE + path.sep) || !fs.existsSync(file)) { r.writeHead(404); r.end(); return; }
  let body = fs.readFileSync(file);
  if (swap && p.endsWith(swap.file)) {
    const text = body.toString();
    if (!text.includes(swap.from)) throw new Error(`the break finds nothing in ${swap.file}: ${swap.from}`);
    body = text.replace(swap.from, swap.to);
  }
  r.writeHead(200, { 'content-type': TYPES[p.split('.').pop()] || 'text/plain' }); r.end(body);
});
await new Promise((r) => server.listen(0, '127.0.0.1', r));
const URL_ = `http://127.0.0.1:${server.address().port}/claude-routines/live/`;

async function run(browser, viewport, colorScheme = 'light') {
  const A = {}, errors = [];
  const visit = async (mark, hash = '', js = true) => {
    const ctx = await browser.newContext({ viewport, colorScheme, javaScriptEnabled: js });
    if (mark !== undefined) await ctx.addInitScript((v) => { if (!sessionStorage.x) { sessionStorage.x = 1; localStorage.setItem('liveSeen:v1', v); } }, mark);
    const p = await ctx.newPage();
    p.on('pageerror', (e) => errors.push(String(e)));
    await p.goto(URL_ + hash);
    if (js) await p.waitForFunction(() => window.__siteReady, null, { timeout: 5000 }).catch(() => errors.push('the script did not finish'));
    const state = () => p.evaluate(() => ({
      moved: [...document.querySelectorAll('.entry')].map((e) => e.dataset.moved),
      open: [...document.querySelectorAll('.entry > details')].map((d) => d.open),
      line: document.querySelector('[data-news]')?.textContent, mark: document.querySelectorAll('.live-stop').length,
      after: document.querySelector('.live-stop')?.nextElementSibling?.id, ids: [...document.querySelectorAll('.entry')].map((e) => e.id),
      stored: (localStorage.getItem('liveSeen:v1') || '').replace(/"/g, '') || null,
      wide: document.documentElement.scrollWidth - innerWidth,
      small: [...document.querySelectorAll('.entry > details > summary')].filter((s) => s.getBoundingClientRect().height < 32).length,
    }));
    return { p, state, done: () => ctx.close() };
  };
  let v = await visit();
  await v.p.waitForTimeout(250);                   // the observer's first call comes after load
  let s = await v.state();
  const newest = s.moved[0], times = [...new Set(s.moved)];
  if (times.length < 2) return { data: [false, 'the built feed needs entries of two different times'] };
  A.order = [s.moved.every((m, i) => !i || m <= s.moved[i - 1]), `${s.moved.length} entries`];
  A.fits = [s.wide <= 0 && s.small === 0, `${s.wide}px over, ${s.small} headlines too small to tap`];
  A.first = [s.open.every(Boolean) && !s.line && !s.mark, `first visit: ${s.open.filter(Boolean).length} open`];
  A.glance = [s.stored === null, `after a glance the mark is ${s.stored}`];
  await v.p.evaluate(() => document.querySelector('[data-end]').scrollIntoView());
  await v.p.waitForFunction(() => localStorage.getItem('liveSeen:v1'), null, { timeout: 2000 }).catch(() => {});
  s = await v.state();
  A.end = [s.stored === newest, `at the end the mark is ${s.stored}, the newest is ${newest}`];
  await v.p.reload(); await v.p.waitForFunction(() => window.__siteReady); s = await v.state();
  A.nothing = [s.open.every((o) => !o) && /^Nothing new/.test(s.line) && !s.mark, `read to the end: ${s.open.filter(Boolean).length} open, "${s.line}"`];
  await v.done();
  v = await visit(JSON.stringify(times[1])); s = await v.state();
  const fresh = s.moved.filter((m) => m > times[1]).length;
  A.back = [s.open.every((o, i) => o === i < fresh) && s.line.startsWith(`${fresh} stor`) && s.mark === 1 && s.after === s.ids[fresh],
    `${fresh} new: ${s.open.filter(Boolean).length} open, "${s.line}", ${s.mark} line before ${s.after}`];
  await v.done();
  v = await visit('{"broken'); s = await v.state();
  A.broken = [s.open.every(Boolean), 'an unreadable mark counts as a first visit'];
  const last = s.ids[s.ids.length - 1];
  await v.done();
  v = await visit(undefined, '#%'); s = await v.state();
  A.oddLink = [await v.p.evaluate(() => document.documentElement.classList.contains('js')), 'an unreadable address does not stop the script'];
  await v.done();
  v = await visit(JSON.stringify(newest), '#' + last); s = await v.state();
  A.link = [s.open[s.open.length - 1] && s.open.filter(Boolean).length === 1, `a link to ${last} opens it alone`];
  await v.done();
  v = await visit(undefined, '', false);
  A.noScript = [await v.p.$$eval('.entry > details', (d) => d.length > 0 && d.every((x) => x.open)), 'without script every entry is open'];
  await v.done();
  A.errors = [errors.length === 0, errors.join('; ') || 'none'];
  return A;
}

let bad = 0;
const jobs = [[chromium, 390, 'light'], [chromium, 390, 'dark'], [chromium, 1280, 'light'], [webkit, 390, 'light']];
const browsers = new Map();
for (const [type, width, scheme] of jobs) {
  if (!browsers.has(type)) browsers.set(type, await type.launch());
  const A = await run(browsers.get(type), { width, height: 844 }, scheme);
  const failed = Object.entries(A).filter(([, [ok]]) => !ok);
  bad += failed.length;
  console.log(`${type.name()} ${width} ${scheme}: ${Object.keys(A).length - failed.length} pass${failed.map(([k, [, d]]) => `\n  FAIL ${k}: ${d}`).join('')}`);
}
if (process.env.FAULTS !== '0') {
  const FAULTS = [
    ['first', { file: 'live.js', from: 'if (seen) {', to: 'if (true) {' }],
    ['order', { file: 'live/index.html', from: 'data-moved="2', to: 'data-moved="1' }],
    ['errors', { file: 'live.js', from: 'window.__siteReady = true;', to: "window.__siteReady = true; throw new Error('broken');" }],
    ['oddLink', { file: 'live.js', from: "} catch { /* not an address of ours */ }", to: "} finally { /* */ }" }],
    ['glance', { file: 'live.js', from: 'if (!hits.some((h) => h.isIntersecting)) return;', to: '' }],
    ['end', { file: 'live.js', from: 'save(KEY, newest);', to: '' }],
    ['back', { file: 'live.js', from: '.open = false;', to: ';' }],
    ['back', { file: 'live.js', from: 'first.before(mark);', to: 'first.after(mark);' }],
    ['nothing', { file: 'live.js', from: "'Nothing new since your last visit.'", to: "''" }],
    ['broken', { file: 'live.js', from: "typeof stored === 'string' &&", to: "typeof stored !== 'string' ? '9' :" }],
    ['link', { file: 'live.js', from: 'if (box) { box.open = true;', to: 'if (box) {' }],
    ['noScript', { file: 'live/index.html', from: '<details open>', to: '<details>' }],
    ['fits', { file: 'live.css', from: '.live-day { ', to: '.live-day { inline-size: 1500px; ' }],
  ];
  let caught = 0;
  for (const [key, f] of FAULTS) {
    swap = f;
    const A = await run(browsers.get(chromium), { width: 390, height: 844 });
    swap = null;
    const hit = A[key] && !A[key][0];
    caught += hit ? 1 : 0;
    if (!hit) console.log(`MISSED ${key}: ${f.from}`);
  }
  console.log(`${caught}/${FAULTS.length} deliberate breaks caught`);
  bad += FAULTS.length - caught;
}
for (const b of browsers.values()) await b.close();
server.close();
console.log(bad ? `RESULT: ${bad} failure(s)` : 'RESULT: ALL PASS');
process.exit(bad ? 1 : 0);
