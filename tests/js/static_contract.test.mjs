// §2.8 static PWA contract, mirrored from scripts/verify_pwa.py so Slice B catches regressions early.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const PWA = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../pwa');
const read = (p) => readFileSync(path.join(PWA, p), 'utf8');
const jsFiles = readdirSync(path.join(PWA, 'js')).filter((f) => f.endsWith('.js')).map((f) => 'js/' + f);
const html = read('index.html');

test('index.html: manifest link and a single strict CSP meta', () => {
  assert.ok(html.includes('rel="manifest" href="./manifest.json"'));
  const metas = [...html.matchAll(/<meta\s+http-equiv="Content-Security-Policy"\s+content="([^"]*)"/gi)];
  assert.equal(metas.length, 1);
  const csp = metas[0][1];
  for (const need of ["default-src 'self'", "script-src 'self'", "object-src 'none'", "base-uri 'self'"]) assert.ok(csp.includes(need), need);
  for (const bad of ["'unsafe-inline'", "'unsafe-eval'", '*', 'http:', 'https:']) assert.ok(!csp.includes(bad), bad);
});

test('index.html: external module entry only, no inline style/handlers', () => {
  const scripts = [...html.matchAll(/<script\b([^>]*)>/gi)];
  assert.ok(scripts.length >= 1);
  for (const s of scripts) assert.match(s[1], /\ssrc=/);
  assert.ok(html.includes('<script type="module" src="./js/app.js">'));
  assert.ok(!/<style/i.test(html));
  assert.ok(!/style=/i.test(html));
  assert.ok(!/\son[a-z]+=/i.test(html));
  assert.ok(!/maximum-scale|user-scalable/.test(html));
});

test('no HTML string sinks in js/*.js, sw.js, index.html', () => {
  const banned = ['innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval(', 'new Function(',
    "setAttribute('style'", 'setAttribute("style"'];
  for (const f of [...jsFiles, 'sw.js', 'index.html']) {
    const src = read(f);
    for (const b of banned) assert.ok(!src.includes(b), `${f} contains ${b}`);
  }
});

test('no runtime y-flip anywhere in pwa/**/*.{html,js,css}', () => {
  const files = ['index.html', 'sw.js', ...jsFiles, ...readdirSync(path.join(PWA, 'css')).map((f) => 'css/' + f)];
  for (const f of files) assert.ok(!/scale\(\s*1\s*,\s*-1\s*\)/.test(read(f)), f);
});

test('app.js registers ./sw.js', () => {
  assert.ok(read('js/app.js').includes("serviceWorker.register('./sw.js'"));
});

test('manifest: relative id/start_url/scope and icons', () => {
  const m = JSON.parse(read('manifest.json'));
  for (const k of ['id', 'start_url', 'scope']) assert.ok(m[k].startsWith('./'), k);
  for (const ic of m.icons) assert.match(ic.src, /^\.\/icon-(192|512)\.png$/);
});
